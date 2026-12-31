# pylint: disable=C0103,C0114,C0115,C0116
r"""Escapes belong to the span they are written in (GH #329, #336, #339).

A quoted string or a heredoc body is not one run of literal characters. HCL
reads `${...}` and `%{...}` as expression source, and `$${`/`%%{` as escapes
for a literal `${`/`%{`. Three defects came from ignoring that:

* the writer resolved four escapes where the reader resolves nine (#329),
* `$${` and `%%{` were returned doubled by the value form, which is not what
  Terraform evaluates them to (#336),
* and both the escaping and the unescaping ran over interpolation text, which
  belongs to an expression rather than to this string (#339).

Every expectation below was checked against OpenTofu v1.12.5.
"""

from unittest import TestCase

from hcl2.api import dumps, loads, parses, reconstruct
from hcl2.deserializer import DeserializerOptions
from hcl2.rules.directives import TemplateIfRule
from hcl2.rules.strings import InterpolationRule, _escape_for_quoted_source
from hcl2.template import INTERPOLATION, LITERAL, has_quoted_spelling, split_template
from hcl2.utils import SerializationOptions, process_escape_sequences

FLAT = SerializationOptions(preserve_heredocs=False)
VALUE = SerializationOptions(preserve_heredocs=False, strip_string_quotes=True)
QUOTED_VALUE = SerializationOptions(strip_string_quotes=True)
HEREDOCS = DeserializerOptions(strings_to_heredocs=True)


class TestSplitTemplate(TestCase):
    def test_plain_text_is_one_literal(self):
        self.assertEqual(list(split_template("plain")), [(LITERAL, "plain")])

    def test_an_interpolation_is_its_own_span(self):
        self.assertEqual(
            list(split_template('a${upper("x")}b')),
            [(LITERAL, "a"), (INTERPOLATION, '${upper("x")}'), (LITERAL, "b")],
        )

    def test_an_escaped_marker_stays_literal(self):
        # The `${` inside `$${` must not open a span -- which is why the scan
        # cannot be split into "find boundaries" then "resolve escapes".
        self.assertEqual(list(split_template("a$${esc}b")), [(LITERAL, "a$${esc}b")])
        self.assertEqual(list(split_template("a%%{d}b")), [(LITERAL, "a%%{d}b")])

    def test_braces_inside_a_nested_string_do_not_close_the_span(self):
        self.assertEqual(list(split_template('${ {k = "}"} }')), [(INTERPOLATION, '${ {k = "}"} }')])

    def test_a_directive_is_expression_source_too(self):
        self.assertEqual(
            list(split_template("%{ if x }t%{ endif }")),
            [
                (INTERPOLATION, "%{ if x }"),
                (LITERAL, "t"),
                (INTERPOLATION, "%{ endif }"),
            ],
        )

    def test_an_unbalanced_span_is_literal(self):
        """Nothing closes it, so it is text -- and text is what gets escaped.

        Calling it an expression meant nothing escaped it, and the heredoc
        paths then wrote raw newlines and unescaped quotes into what the API
        calls quoted-string source. A serializer is still the wrong place to
        reject what the parser accepted, so this does not raise; it produces
        something well-formed instead.
        """
        self.assertEqual(list(split_template("x ${a")), [(LITERAL, "x ${a")])

    def test_an_unbalanced_span_still_gets_escaped(self):
        self.assertEqual(
            loads('x = <<EOT\nlone ${ open\nsay "hi"\nEOT\n', serialization_options=FLAT)["x"],
            '"lone ${ open\\nsay \\"hi\\"\\n"',
        )

    def test_a_real_interpolation_is_left_alone(self):
        self.assertEqual(loads("a = <<EOT\n${keep}\nEOT\n", serialization_options=VALUE)["a"], "${keep}\n")

    def test_a_doubled_sigil_without_a_brace_is_not_an_escape(self):
        self.assertEqual(loads('a = "$$x %%y"\n', serialization_options=QUOTED_VALUE)["a"], "$$x %%y")


class TestTheWriterResolvesEveryEscape(TestCase):
    """A heredoc body is literal, so the quoted form's escapes must be resolved.

    The writer knew four of them, while the reader resolves nine, so `\t` was
    written into the body as a backslash and a `t` -- two characters where
    Terraform reads one tab.
    """

    def _body(self, value: str) -> str:
        return dumps({"a": value}, deserializer_options=HEREDOCS)

    def test_a_tab_becomes_a_tab(self):
        self.assertEqual(self._body(r'"a\tb\n"'), "a = <<EOF\na\tb\nEOF\n")

    def test_a_literal_non_ascii_character_survives(self):
        self.assertEqual(self._body(r'"café\n"'), "a = <<EOF\ncafé\nEOF\n")

    def test_a_wide_unicode_escape_becomes_its_character(self):
        self.assertEqual(self._body(r'"\U0001F600\n"'), "a = <<EOF\n\U0001f600\nEOF\n")


class TestEscapesDoNotCrossIntoAnExpression(TestCase):
    r"""Inside `${...}` the text belongs to an expression, not to this string.

    OpenTofu reads `"${upper("a")}"` as `A` and rejects `"${upper(\"a\")}"`
    outright, so escaping through an interpolation does not merely look wrong:
    it produces source the reference implementation will not parse. In the
    other direction `"${upper("a\"b")}"` is `A"B`, so resolving that `\"` would
    close the nested literal early.
    """

    def test_flattening_leaves_the_interpolation_verbatim(self):
        self.assertEqual(
            loads('a = <<EOT\n${upper("a")}\nEOT\n', serialization_options=FLAT)["a"],
            '"${upper("a")}\\n"',
        )

    def test_flattening_still_escapes_the_literal_text_around_it(self):
        self.assertEqual(
            loads('a = <<EOT\nsay "hi" ${x}\nEOT\n', serialization_options=FLAT)["a"],
            '"say \\"hi\\" ${x}\\n"',
        )

    def test_writing_leaves_a_nested_literals_escape_alone(self):
        self.assertEqual(
            dumps({"a": '"${upper("a\\"b")}\\n"'}, deserializer_options=HEREDOCS),
            'a = <<EOF\n${upper("a\\"b")}\nEOF\n',
        )

    def test_the_pair_round_trips(self):
        source = 'a = <<EOT\n${upper("a")}\nEOT\n'
        flattened = loads(source, serialization_options=FLAT)
        restored = dumps(flattened, deserializer_options=HEREDOCS)
        self.assertEqual(
            loads(restored, serialization_options=VALUE)["a"],
            loads(source, serialization_options=VALUE)["a"],
        )


class TestBracesThatAreNotStructural(TestCase):
    r"""Three things inside an expression may carry a brace that does not nest.

    A string literal was handled from the start. Comments were not, and HCL
    writes them three ways: OpenTofu evaluates `${1 /* } */ + 2}` to 3, so a
    scan that counts that brace closes the expression inside itself and hands
    the rest back as literal text -- which flattening then escapes, rewriting
    expression source.
    """

    def test_a_brace_in_a_block_comment(self):
        self.assertEqual(list(split_template("${1 /* } */ + 2}")), [(INTERPOLATION, "${1 /* } */ + 2}")])

    def test_a_brace_in_a_hash_comment(self):
        self.assertEqual(
            list(split_template('${ foo( # }\n  "a") }')),
            [(INTERPOLATION, '${ foo( # }\n  "a") }')],
        )

    def test_a_brace_in_a_slash_comment(self):
        self.assertEqual(list(split_template("${ a // }\n }")), [(INTERPOLATION, "${ a // }\n }")])

    def test_a_brace_in_a_string_literal(self):
        self.assertEqual(list(split_template('${ {k = "}"} }')), [(INTERPOLATION, '${ {k = "}"} }')])

    def test_an_unterminated_comment_does_not_hang(self):
        # The comment swallows the closing brace, so nothing closes the span
        # and it is literal by the rule above -- what matters here is that
        # the scan terminates.
        self.assertEqual(list(split_template("${ a /* } ")), [(LITERAL, "${ a /* } ")])

    def test_flattening_leaves_a_commented_expression_alone(self):
        self.assertEqual(
            loads("a = <<EOT\n${1 /* } */ + 2}\nEOT\n", serialization_options=FLAT)["a"],
            '"${1 /* } */ + 2}\\n"',
        )


class TestEscapeResolutionCannotChangeWhatIsCode(TestCase):
    r"""Resolving escapes can spell a sigil that was not in the source.

    `"${foo}"` is the six literal characters `${foo}` to
    Terraform -- escapes resolve at token level and the result is not
    rescanned. Written into a heredoc body, which is not escaped at all, those
    characters are a live interpolation. The reverse happens too:
    `"$${b}"` resolves to `$${b}`, demoting an interpolation to escaped
    text. Either way the value changes, so the conversion is refused and the
    value stays quoted -- as it already does for a lone carriage return.
    """

    def _written(self, value: str) -> str:
        return dumps({"x": value}, deserializer_options=HEREDOCS)

    def test_a_synthesised_sigil_keeps_the_value_quoted(self):
        # The value is `\u0024\u007bfoo\u007d\n`, spelled with chr() so this
        # test's own source cannot be confused with the characters it means.
        esc = chr(92) + "u"
        source = '"' + esc + "0024" + esc + "007bfoo" + esc + "007d" + chr(92) + "n" + '"'
        self.assertEqual(self._written(source), "x = " + source + "\n")

    def test_a_demoted_interpolation_keeps_the_value_quoted(self):
        source = '"' + chr(92) + "u0024" + "${b}" + chr(92) + "n" + '"'
        self.assertEqual(self._written(source), "x = " + source + "\n")

    def test_a_real_interpolation_still_converts(self):
        self.assertEqual(self._written(r'"${b}\n"'), "x = <<EOF\n${b}\nEOF\n")

    def test_an_ordinary_escape_still_converts(self):
        self.assertEqual(self._written(r'"a\tb\n"'), "x = <<EOF\na\tb\nEOF\n")


class TestABackslashPairIsOneUnit(TestCase):
    r"""The scan must not enter string mode at the quote of a `\"`.

    It did, then read the real closing quote as another escape and ran to the
    end of the text -- so a span containing the grammar's own `\"..\"` form
    swallowed everything after it into one interpolation, and the trailing
    newline never reached the writer's newline check.
    """

    def test_an_escaped_quote_does_not_open_a_string(self):
        self.assertEqual(
            list(split_template(r"a\"${f(\"a\")}b")),
            [(LITERAL, r"a\""), (INTERPOLATION, r"${f(\"a\")}"), (LITERAL, "b")],
        )

    def test_an_escaped_quote_inside_a_nested_literal(self):
        self.assertEqual(list(split_template(r'${ "a\"b" }')), [(INTERPOLATION, r'${ "a\"b" }')])


class TestTheEscaperMatchesTheResolver(TestCase):
    r"""The two halves spell the same alphabet, and drift is how #329 happened.

    `process_escape_sequences` resolves seven markers; `_escape_for_quoted_source`
    writes four. The two it does not write -- `\t` and the unicode forms -- are
    deliberate: a tab and an accented character are legal inside a quoted
    string as themselves, so escaping them is unnecessary rather than wrong.
    What matters is that every marker the escaper *does* write is one the
    resolver reads back, so a value survives the round trip.
    """

    ESCAPED = {"\\": "\\\\", '"': '\\"', "\r": "\\r", "\n": "\\n"}

    def test_every_escape_written_is_read_back(self):
        for character, written in self.ESCAPED.items():
            with self.subTest(character=character):
                self.assertEqual(_escape_for_quoted_source(character), written)
                self.assertEqual(process_escape_sequences(written), character)

    def test_a_body_of_every_escaped_character_round_trips(self):
        body = "".join(self.ESCAPED)
        self.assertEqual(process_escape_sequences(_escape_for_quoted_source(body)), body)

    def test_characters_left_unescaped_are_legal_as_themselves(self):
        # A tab and a non-ASCII character need no escape inside a quoted
        # string, so the escaper leaves them; the resolver still reads the
        # escaped spelling if a document uses it.
        self.assertEqual(_escape_for_quoted_source("a\té"), "a\té")
        self.assertEqual(process_escape_sequences(r"a\tb"), "a\tb")
        self.assertEqual(process_escape_sequences(r"café"), "café")


class TestTheWriterResolvesUnicodeEscapes(TestCase):
    r"""`\uNNNN` and `\UNNNNNNNN`, written as escapes rather than as the character.

    `TestTheWriterResolvesEveryEscape` covers a literal non-ASCII character, which
    the writer passed through even before it resolved the escape forms.
    """

    def test_a_bmp_escape_becomes_its_character(self):
        source = '"' + chr(92) + "u00e9" + chr(92) + "n" + '"'
        self.assertEqual(dumps({"a": source}, deserializer_options=HEREDOCS), "a = <<EOF\né\nEOF\n")

    def test_a_wide_escape_becomes_its_character(self):
        source = '"' + chr(92) + "U0001F600" + chr(92) + "n" + '"'
        self.assertEqual(dumps({"a": source}, deserializer_options=HEREDOCS), "a = <<EOF\n\U0001f600\nEOF\n")


class TestADirectiveDoesNotHideTheMarkers(TestCase):
    """A directive and everything it encloses arrive as one part.

    So a `$${` written between `%{ if }` and `%{ endif }` never reached the
    branch that resolves markers, and stayed doubled -- while the same content
    in a heredoc resolved, because that path works on text rather than parts.
    The two source forms disagreed for identical content.
    """

    def _quoted(self, body: str) -> str:
        return loads(f'a = "{body}"\n', serialization_options=QUOTED_VALUE)["a"]

    def _heredoc(self, body: str) -> str:
        return loads(f"a = <<EOT\n{body}\nEOT\n", serialization_options=VALUE)["a"]

    def test_a_marker_inside_a_directive_resolves(self):
        self.assertEqual(self._quoted("%{ if true }$${lit}%{ endif }"), "%{ if true }${lit}%{ endif }")

    def test_the_two_forms_agree(self):
        body = "%{ if true }$${lit}%{ endif }"
        self.assertEqual(self._quoted(body), self._heredoc(body).rstrip("\n"))

    def test_a_directive_without_a_marker_is_unchanged(self):
        self.assertEqual(self._quoted("%{ if x }t%{ endif }"), "%{ if x }t%{ endif }")

    def test_an_interpolation_is_still_left_alone(self):
        self.assertEqual(self._quoted("pre${var.x}post"), "pre${var.x}post")


class TestAStringInsideAnExpressionIsItselfATemplate(TestCase):
    r"""A `${` in a nested string literal opens an expression of its own.

    Every expected value below was evaluated by OpenTofu v1.12.5 rather than
    read off the spec. Scanning for the next quote ended the outer literal at
    the one that *opens* the innermost one, so the brace that followed was
    counted as structural and the whole span came back unbalanced -- which
    hands expression source to the literal path, where its quotes get escaped.
    """

    def _kinds(self, body: str) -> list:
        return [kind for kind, _ in split_template(body)]

    def _spans(self, body: str) -> list:
        return list(split_template(body))

    def test_a_brace_in_a_nested_expressions_string(self):
        # tofu: "a ${upper("v${ "{" }w")} b" -> a V{W b
        body = 'a ${upper("v${ "{" }w")} b'
        self.assertEqual(self._kinds(body), [LITERAL, INTERPOLATION, LITERAL])

    def test_that_span_covers_the_whole_expression(self):
        body = 'a ${upper("v${ "{" }w")} b'
        self.assertEqual(self._spans(body)[1], (INTERPOLATION, '${upper("v${ "{" }w")}'))

    def test_three_levels_of_nesting(self):
        # tofu: "a ${upper("p${ lower("Q${ "{" }R") }s")} b" -> a PQ{RS b
        body = 'a ${upper("p${ lower("Q${ "{" }R") }s")} b'
        self.assertEqual(self._kinds(body), [LITERAL, INTERPOLATION, LITERAL])

    def test_an_escape_in_a_nested_string_opens_nothing(self):
        # tofu: "a ${upper("v$${x}w")} b" -> a V${X}W b
        body = 'a ${upper("v$${x}w")} b'
        self.assertEqual(self._spans(body)[1], (INTERPOLATION, '${upper("v$${x}w")}'))

    def test_a_directive_nested_in_a_string(self):
        # tofu: "a ${upper("v%{ if true }y%{ endif }w")} b" -> a VYW b
        body = 'a ${upper("v%{ if true }y%{ endif }w")} b'
        self.assertEqual(self._kinds(body), [LITERAL, INTERPOLATION, LITERAL])

    def test_an_unterminated_nested_expression_is_still_literal(self):
        # No closing brace anywhere, so nothing is an interpolation.
        self.assertEqual(self._kinds('a ${upper("v${ x") b'), [LITERAL])


class TestABackslashInAHeredocIsLiteral(TestCase):
    r"""A heredoc body interprets no escape, so a backslash there is a character.

    The scan treated `\` as escaping whatever followed it, which is right for a
    quoted string and wrong for a heredoc: OpenTofu v1.12.6 evaluates
    `<<EOF\nC:\${upper("a")}\nEOF` to `C:\A\n` -- the interpolation is live --
    and `<<EOF\n\$${x}\nEOF` to `\${x}\n`, the escape resolved after a literal
    backslash. Skipping the backslash hid both from every heredoc path.
    """

    def test_the_split_sees_the_interpolation(self):
        self.assertEqual(
            list(split_template('C:\\${upper("a")}', heredoc=True)),
            [(LITERAL, "C:\\"), (INTERPOLATION, '${upper("a")}')],
        )

    def test_a_quoted_string_still_pairs_the_backslash(self):
        self.assertEqual(list(split_template("a\\\\b")), [(LITERAL, "a\\\\b")])

    def test_flattening_leaves_the_expression_unescaped(self):
        result = loads('x = <<EOF\nC:\\${upper("a")}\nEOF\n', serialization_options=FLAT)["x"]
        self.assertEqual(result, '"C:\\\\${upper("a")}\\n"')

    def test_the_value_form_resolves_the_escape_after_a_backslash(self):
        result = loads("x = <<EOF\n\\$${x}\nEOF\n", serialization_options=VALUE)["x"]
        self.assertEqual(result, "\\${x}\n")

    def test_a_multi_line_body_after_a_backslash_round_trips(self):
        source = 'x = <<EOF\nC:\\${upper("a")}\nEOF\n'
        flat = loads(source, serialization_options=FLAT)
        self.assertEqual(
            loads(dumps(flat), serialization_options=VALUE), loads(source, serialization_options=VALUE)
        )


class TestAnEscapedMarkerResolvesItsOwnEscapes(TestCase):
    r"""`$${...}` is literal text, so the escapes inside it resolve like any other.

    OpenTofu v1.12.6 evaluates `"$${a\tb}"` to `${a<TAB>b}` and
    `"%{ if true }$${z}\t%{ endif }"` to `${z}<TAB>`. The value form dropped
    the extra sigil but left `\t` as two characters in the first, and in a
    directive resolved the marker but not the tab beside it.
    """

    def test_inside_an_escaped_interpolation(self):
        self.assertEqual(loads('x = "$${a\\tb}"\n', serialization_options=QUOTED_VALUE)["x"], "${a\tb}")

    def test_inside_an_escaped_directive(self):
        self.assertEqual(loads('x = "%%{a\\tb}"\n', serialization_options=QUOTED_VALUE)["x"], "%{a\tb}")

    def test_beside_a_marker_inside_a_directive(self):
        result = loads('x = "%{ if c }$${z}\\t%{ endif }"\n', serialization_options=QUOTED_VALUE)["x"]
        self.assertEqual(result, "%{ if c }${z}\t%{ endif }")

    def test_the_directive_itself_is_left_alone(self):
        # A literal written inside the directive is expression source.
        result = loads('x = "%{ if c == "a\\tb" }y%{ endif }"\n', serialization_options=QUOTED_VALUE)["x"]
        self.assertEqual(result, '%{ if c == "a\\tb" }y%{ endif }')


class TestWritingAStringSplitsItOnItsOwnSpans(TestCase):
    r"""Writing a quoted string back splits it where the reader would.

    `dumps` split a string with a regex that knew nothing of string literals,
    then stripped a `"` from both edges of every piece rather than from the
    string once. Beside an interpolation that ate the backslash-quote pair's
    quote: `"a \"${"b"}\" c"` came back as `"a \${"b"}\" c"`, which OpenTofu
    rejects with "Invalid escape sequence" -- and a flattened JSON policy, the
    commonest heredoc there is, did the same. A brace in a nested literal
    crashed the split outright. OpenTofu v1.12.6 evaluates each source below
    and its rewritten form to the same value.
    """

    def test_an_escaped_quote_beside_an_interpolation(self):
        source = 'x = "a \\"${"b"}\\" c"\n'
        self.assertEqual(dumps(loads(source)), source)

    def test_a_flattened_json_policy(self):
        source = 'x = <<EOF\n{\n  "Resource": "${upper("arn")}"\n}\nEOF\n'
        written = dumps(loads(source, serialization_options=FLAT))
        self.assertEqual(written, 'x = "{\\n  \\"Resource\\": \\"${upper("arn")}\\"\\n}\\n"\n')

    def test_a_brace_inside_a_nested_literal(self):
        source = 'x = <<EOF\na ${"\\"}"} b\nEOF\n'
        written = dumps(loads(source, serialization_options=FLAT))
        self.assertEqual(written, 'x = "a ${"\\"}"} b\\n"\n')

    def test_escaped_markers_still_round_trip(self):
        source = 'x = "aaa$${bbb}ccc${"ddd-${1}"}%%{e}"\n'
        self.assertEqual(dumps(loads(source)), source)


class TestAnInterpolationCanStripWhitespace(TestCase):
    """`${~ ...}` and `${... ~}` are interpolations, not a syntax error.

    The grammar gave the strip marker to the directives only, so a quoted
    string using one on an interpolation failed to parse at all -- in `loads`,
    and in `dumps` of a dict that carried one. OpenTofu v1.12.6 evaluates
    `"a ${~ "b"} c"` to `ab c`, `"a ${"b" ~} c"` to `a bc`, and
    `"p ${~ "q" ~} r"` to `pqr`.
    """

    CASES = (
        'x = "a ${~ "b"} c"\n',
        'x = "a ${"b" ~} c"\n',
        'x = "p ${~ "q" ~} r"\n',
        'x = "a ${~ b} c"\n',
    )

    def test_each_loads_and_writes_back(self):
        for source in self.CASES:
            with self.subTest(source=source):
                self.assertEqual(dumps(loads(source)), source)

    def test_the_serialized_form_keeps_the_markers(self):
        self.assertEqual(loads('x = "a ${~ "b"} c"\n')["x"], '"a ${~ "b"} c"')
        self.assertEqual(loads('x = "a ${b ~} c"\n')["x"], '"a ${b ~} c"')

    def test_the_markers_are_spaced_like_a_directives(self):
        self.assertEqual(loads('x = "a ${~"b"~} c"\n')["x"], '"a ${~ "b" ~} c"')

    def test_a_dict_carrying_one(self):
        self.assertEqual(dumps({"x": '"a ${~ b}"'}), 'x = "a ${~ b}"\n')

    def test_the_value_form_keeps_the_expression_source(self):
        self.assertEqual(loads('x = "a ${~ b} c"\n', serialization_options=QUOTED_VALUE)["x"], "a ${~ b} c")

    def test_a_heredoc_with_one_still_round_trips(self):
        source = 'x = <<EOF\na\n${~ "b"}\nEOF\n'
        self.assertEqual(dumps(loads(source)), source)


class TestHasQuotedSpelling(TestCase):
    def _check(self, body):
        return has_quoted_spelling(split_template(body, heredoc=True))

    def test_one_line_spans_have_one(self):
        for body in (
            "plain\n",
            "a ${b} c\n",
            '${upper("v${"x"}w")}\n',
            "${1 /* } */ + 2}\n",
            "literal ~} text\n",
        ):
            with self.subTest(body=body):
                self.assertTrue(self._check(body))

    def test_a_span_across_a_line_has_none(self):
        for body in ("${\n  1 + 2\n}\n", "${a # comment\n}\n", "${a\r\n}\n"):
            with self.subTest(body=body):
                self.assertFalse(self._check(body))

    def test_a_strip_marker_has_none(self):
        for body in (
            "a ${~ b}\n",
            "a ${b ~}\n",
            "%{~ if a }x%{ endif }\n",
            "%{ for s in l ~}\n${s}\n%{ endfor }\n",
        ):
            with self.subTest(body=body):
                self.assertFalse(self._check(body))


class TestEscapedMarkersOnlyConsumeTheirSigil(TestCase):
    """`$${` and `%%{` are 3-character escapes, not brace-delimited tokens.

    The HCL2 spec escapes `${` as `$${` and `%{` as `%%{` with no closing `}`.
    Matching `[^}]*}` let an escaped opener cross quotes, newlines, and live
    interpolations or directives up to the next `}` anywhere later in the file.
    The expectations in this class follow the spec, not a run of OpenTofu.
    """

    def test_unclosed_escaped_markers_parse(self):
        for source, expected_value in (
            ('x = "$${hello"\n', "${hello"),
            ('x = "%%{hello"\n', "%{hello"),
            ('x = "$${"\n', "${"),
            ('x = "%%{"\n', "%{"),
        ):
            with self.subTest(source=source):
                self.assertEqual(loads(source, serialization_options=QUOTED_VALUE)["x"], expected_value)
                self.assertEqual(dumps(loads(source)), source)
                self.assertEqual(reconstruct(parses(source)), source)

    def test_escaped_marker_does_not_cross_string_boundaries(self):
        self.assertEqual(loads('a = "$${"\nb = "}"\n'), {"a": '"$${"', "b": '"}"'})
        self.assertEqual(loads('a = "%%{"\nb = "}"\n'), {"a": '"%%{"', "b": '"}"'})
        self.assertEqual(loads('x = ["$${", "}"]\n'), {"x": ['"$${"', '"}"']})
        self.assertEqual(
            loads('resource "a" "b" {\n  x = "$${"\n}\n'),
            {"resource": [{'"a"': {'"b"': {"x": '"$${"', "__is_block__": True}}}]},
        )

    def test_live_interpolation_after_escaped_marker_is_parsed(self):
        for source in ('x = "$${${var.name}}"\n', 'x = "%%{${var.name}}"\n'):
            with self.subTest(source=source):
                tree = parses(source)
                parts = tree.body.children[0].expression.expression.string_parts
                self.assertTrue(any(isinstance(part.content, InterpolationRule) for part in parts))
                self.assertEqual(dumps(loads(source)), source)
                self.assertEqual(reconstruct(tree), source)

    def test_live_directive_after_escaped_marker_is_parsed(self):
        source = 'x = "$${foo %{ if var.a }bar%{ endif }}"\n'
        tree = parses(source)
        parts = tree.body.children[0].expression.expression.string_parts
        self.assertTrue(any(isinstance(part.content, TemplateIfRule) for part in parts))
        self.assertEqual(dumps(loads(source)), source)
        self.assertEqual(reconstruct(tree), source)

    def test_nested_escaped_markers_resolve_each_sigil(self):
        self.assertEqual(loads('x = "$${$${a}}"\n', serialization_options=QUOTED_VALUE)["x"], "${${a}}")
        self.assertEqual(loads('x = "%%{%%{a}}"\n', serialization_options=QUOTED_VALUE)["x"], "%{%{a}}")
