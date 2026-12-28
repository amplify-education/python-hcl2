# pylint: disable=C0103,C0114,C0115,C0116
from unittest import TestCase

from hcl2.query.path import PathSegment, QuerySyntaxError, parse_path


class TestParsePath(TestCase):
    def test_simple(self):
        segments = parse_path("resource")
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0], PathSegment("resource", False, None))

    def test_dotted(self):
        segments = parse_path("resource.aws_instance.main")
        self.assertEqual(len(segments), 3)
        self.assertEqual(segments[0].name, "resource")
        self.assertEqual(segments[1].name, "aws_instance")
        self.assertEqual(segments[2].name, "main")

    def test_wildcard(self):
        segments = parse_path("*")
        self.assertEqual(segments[0], PathSegment("*", False, None))

    def test_select_all(self):
        segments = parse_path("variable[*]")
        self.assertEqual(segments[0], PathSegment("variable", True, None))

    def test_index(self):
        segments = parse_path("variable[0]")
        self.assertEqual(segments[0], PathSegment("variable", False, 0))

    def test_complex(self):
        segments = parse_path("resource.aws_instance[*].tags")
        self.assertEqual(len(segments), 3)
        self.assertEqual(segments[0].name, "resource")
        self.assertTrue(segments[1].select_all)
        self.assertEqual(segments[2].name, "tags")

    def test_empty_raises(self):
        with self.assertRaises(QuerySyntaxError):
            parse_path("")

    def test_recursive_descent(self):
        segments = parse_path("a..b")
        self.assertEqual(len(segments), 2)
        self.assertEqual(segments[0], PathSegment("a", False, None))
        self.assertEqual(segments[1], PathSegment("b", False, None, recursive=True))

    def test_recursive_with_index(self):
        segments = parse_path("resource..tags[*]")
        self.assertEqual(len(segments), 2)
        self.assertEqual(segments[1].name, "tags")
        self.assertTrue(segments[1].recursive)
        self.assertTrue(segments[1].select_all)

    def test_recursive_in_middle(self):
        segments = parse_path("a.b..c.d")
        self.assertEqual(len(segments), 4)
        self.assertFalse(segments[0].recursive)
        self.assertFalse(segments[1].recursive)
        self.assertTrue(segments[2].recursive)
        self.assertFalse(segments[3].recursive)

    def test_triple_dot_raises(self):
        with self.assertRaises(QuerySyntaxError):
            parse_path("a...b")

    def test_recursive_at_end_raises(self):
        with self.assertRaises(QuerySyntaxError):
            parse_path("a..")

    def test_leading_dot_raises(self):
        with self.assertRaises(QuerySyntaxError):
            parse_path(".a")

    def test_invalid_segment_raises(self):
        with self.assertRaises(QuerySyntaxError):
            parse_path("123invalid")

    def test_hyphen_in_name(self):
        segments = parse_path("local-exec")
        self.assertEqual(segments[0].name, "local-exec")

    def test_index_large(self):
        segments = parse_path("items[42]")
        self.assertEqual(segments[0].index, 42)

    def test_type_filter(self):
        segments = parse_path("function_call:length")
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0].name, "length")
        self.assertEqual(segments[0].type_filter, "function_call")

    def test_type_filter_with_index(self):
        segments = parse_path("function_call:length[0]")
        self.assertEqual(segments[0].name, "length")
        self.assertEqual(segments[0].type_filter, "function_call")
        self.assertEqual(segments[0].index, 0)

    def test_type_filter_with_wildcard(self):
        segments = parse_path("function_call:*[*]")
        self.assertEqual(segments[0].name, "*")
        self.assertEqual(segments[0].type_filter, "function_call")
        self.assertTrue(segments[0].select_all)

    def test_type_filter_in_recursive(self):
        segments = parse_path("*..function_call:length")
        self.assertEqual(len(segments), 2)
        self.assertTrue(segments[1].recursive)
        self.assertEqual(segments[1].type_filter, "function_call")
        self.assertEqual(segments[1].name, "length")

    def test_no_type_filter(self):
        segments = parse_path("length")
        self.assertIsNone(segments[0].type_filter)

    def test_skip_labels(self):
        segments = parse_path("block~")
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0].name, "block")
        self.assertTrue(segments[0].skip_labels)

    def test_skip_labels_with_bracket(self):
        segments = parse_path("resource~[*]")
        self.assertEqual(segments[0].name, "resource")
        self.assertTrue(segments[0].skip_labels)
        self.assertTrue(segments[0].select_all)

    def test_skip_labels_with_select(self):
        segments = parse_path("block~[select(.ami)]")
        self.assertEqual(segments[0].name, "block")
        self.assertTrue(segments[0].skip_labels)
        self.assertIsNotNone(segments[0].predicate)

    def test_skip_labels_in_path(self):
        segments = parse_path("block~.ami")
        self.assertEqual(len(segments), 2)
        self.assertTrue(segments[0].skip_labels)
        self.assertFalse(segments[1].skip_labels)

    def test_no_skip_labels_by_default(self):
        segments = parse_path("block")
        self.assertFalse(segments[0].skip_labels)

    def test_select_with_trailing_star(self):
        segments = parse_path("variable[select(.default)][*]")
        self.assertEqual(segments[0].name, "variable")
        self.assertIsNotNone(segments[0].predicate)
        self.assertTrue(segments[0].select_all)
        self.assertIsNone(segments[0].index)

    def test_select_with_trailing_index(self):
        segments = parse_path("variable[select(.default)][0]")
        self.assertEqual(segments[0].name, "variable")
        self.assertIsNotNone(segments[0].predicate)
        self.assertFalse(segments[0].select_all)
        self.assertEqual(segments[0].index, 0)

    def test_select_no_trailing_bracket(self):
        segments = parse_path("variable[select(.default)]")
        self.assertIsNotNone(segments[0].predicate)
        self.assertTrue(segments[0].select_all)
        self.assertIsNone(segments[0].index)

    def test_optional_suffix(self):
        segments = parse_path("x?")
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0].name, "x")

    def test_optional_with_bracket(self):
        segments = parse_path("x[*]?")
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0].name, "x")
        self.assertTrue(segments[0].select_all)

    def test_optional_after_select(self):
        segments = parse_path("*[select(.x)]?")
        self.assertEqual(len(segments), 1)
        self.assertIsNotNone(segments[0].predicate)

    def test_optional_produces_same_as_without(self):
        seg_plain = parse_path("resource")
        seg_opt = parse_path("resource?")
        self.assertEqual(seg_plain[0].name, seg_opt[0].name)
        self.assertEqual(seg_plain[0].select_all, seg_opt[0].select_all)

    def test_escaped_quote_in_string(self):
        # Escaped quote inside a quoted string should not terminate it
        segments = parse_path('*[select(.name == "a\\"b")]')
        self.assertEqual(len(segments), 1)
        self.assertIsNotNone(segments[0].predicate)

    # jq compat: .[] as alias for [*]

    def test_jq_iterate_alias(self):
        """resource.[] is equivalent to resource[*]"""
        segments = parse_path("resource.[]")
        expected = parse_path("resource[*]")
        self.assertEqual(segments, expected)

    def test_jq_iterate_alias_chained(self):
        """a.b.[] normalizes to a.b[*]"""
        segments = parse_path("a.b.[]")
        self.assertEqual(len(segments), 2)
        self.assertEqual(segments[0].name, "a")
        self.assertEqual(segments[1].name, "b")
        self.assertTrue(segments[1].select_all)

    def test_jq_iterate_alias_with_continuation(self):
        """resource.[].tags normalizes to resource[*].tags"""
        segments = parse_path("resource.[].tags")
        expected = parse_path("resource[*].tags")
        self.assertEqual(segments, expected)

    def test_jq_dot_before_select(self):
        """module.[select(...)] is equivalent to module[select(...)]"""
        segments = parse_path('module.[select(.source == "a")]')
        expected = parse_path('module[select(.source == "a")]')
        self.assertEqual(segments, expected)
        self.assertEqual(segments[0].name, "module")
        self.assertIsNotNone(segments[0].predicate)

    def test_jq_dot_before_select_with_continuation(self):
        """a.b.[select(...)].c keeps the select on b"""
        segments = parse_path("a.b.[select(.x)].c")
        expected = parse_path("a.b[select(.x)].c")
        self.assertEqual(segments, expected)
        self.assertEqual([seg.name for seg in segments], ["a", "b", "c"])

    def test_jq_dot_before_star_and_index(self):
        """resource.[*] and resource.[0] are equivalent to resource[*] and resource[0]"""
        self.assertEqual(parse_path("resource.[*]"), parse_path("resource[*]"))
        self.assertEqual(parse_path("resource.[0]"), parse_path("resource[0]"))

    def test_jq_dot_after_recursive_descent(self):
        """a..b.[*], .[N] and .[select(...)] are equivalent to the bracket-only spelling"""
        self.assertEqual(parse_path("*..function_call:*.[*]"), parse_path("*..function_call:*[*]"))
        self.assertEqual(parse_path("resource..tags.[0]"), parse_path("resource..tags[0]"))
        segments = parse_path("a..b.[select(.x)].c")
        self.assertEqual(segments, parse_path("a..b[select(.x)].c"))
        self.assertEqual([seg.name for seg in segments], ["a", "b", "c"])
        self.assertEqual([seg.recursive for seg in segments], [False, True, False])
        self.assertIsNotNone(segments[1].predicate)

    def test_jq_dot_after_recursive_descent_keeps_dots_in_brackets(self):
        segments = parse_path('a..b[select(.c == ".[x]")]')
        self.assertEqual(segments[1].predicate.value, ".[x]")

    def test_jq_dot_needs_a_segment_after_recursive_descent(self):
        with self.assertRaisesRegex(QuerySyntaxError, "Expected segment after '..'"):
            parse_path("a...[0]")

    def test_jq_dot_before_select_with_pipe_contains(self):
        """The issue #290 query form parses the same as the bracket-only spelling."""
        dotted = 'module.[select(.source | contains("docker_application"))]'
        bracket = 'module[select(.source | contains("docker_application"))]'
        self.assertEqual(parse_path(dotted), parse_path(bracket))
        self.assertEqual(parse_path(dotted)[0].name, "module")
        self.assertIsNotNone(parse_path(dotted)[0].predicate)

    def test_select_with_closing_paren_bracket_in_string(self):
        segments = parse_path('resource[select(.name == "a)]b")]')
        self.assertEqual(segments[0].name, "resource")
        self.assertEqual(segments[0].predicate.value, "a)]b")

        segments = parse_path('resource[select(.name | contains(")]"))]')
        self.assertEqual(segments[0].name, "resource")
        self.assertEqual(segments[0].predicate.accessor.builtin, "contains")
        self.assertEqual(segments[0].predicate.accessor.builtin_arg, ")]")

    def test_select_with_nested_parens_and_quoted_paren(self):
        segments = parse_path('resource[select(any(.tags; .key == "a)"))][0]')
        self.assertEqual(segments[0].name, "resource")
        self.assertEqual(segments[0].index, 0)
        self.assertEqual(segments[0].predicate.predicate.value, "a)")

    def test_select_with_escaped_backslash_before_closing_quote(self):
        segments = parse_path('resource[select(.name == "foo\\\\")]')
        self.assertEqual(segments[0].predicate.value, "foo\\")

    def test_recursive_descent_with_quoted_brackets_and_dots(self):
        segments = parse_path('a..b[select(.c == "x].y")].d')
        self.assertEqual([seg.name for seg in segments], ["a", "b", "d"])
        self.assertEqual([seg.recursive for seg in segments], [False, True, False])
        self.assertEqual(segments[1].predicate.value, "x].y")

        segments = parse_path('a..b[select(.c == "[")].d')
        self.assertEqual([seg.name for seg in segments], ["a", "b", "d"])
        self.assertEqual(segments[1].predicate.value, "[")

    def test_jq_iterate_inside_quoted_string_preserved(self):
        segments = parse_path('resource[select(.name == ".[]")]')
        self.assertEqual(segments[0].predicate.value, ".[]")
