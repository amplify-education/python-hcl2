# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](http://keepachangelog.com/en/1.0.0/)
and this project adheres to [Semantic Versioning](http://semver.org/spec/v2.0.0.html).
Minor releases may also correct wrong output, change advanced APIs, drop end-of-life Python
versions or restrict behaviour for security; see [Versioning](README.md#versioning).

## \[Unreleased\]

### Changed

- The escapes `$${` and `%%{` in a quoted string end after the brace. They used to run on to the
  next `}`, also past the end of the string: `a = "$${"` followed by `b = "}"` loaded as the single
  attribute `a`, and `"$${hello"` did not parse. An interpolation or directive before that `}`, as in
  `"$${${var.name}}"`, was taken as text; it is now parsed and reformatted like any other, and raises
  if it has a comment before its `}`. With `strip_string_quotes`, `"$${$${a}}"` loads as `${${a}}`
  instead of `${$${a}}`. In the rule tree, `"$${literal}"` has two string parts instead of one.

## \[8.4.0\] - 2026-12-29

### Security

- Harden the `hq` restricted evaluator against a sandbox escape: attribute access is now
  restricted to an explicit allowlist instead of a dunder-prefix denylist, closing escapes that
  reached the real builtins through non-dunder internals (e.g. a generator's `gi_frame` →
  `f_globals`). The allowlist also excludes `str.format` (its `{0.attr[key]}` fields resolve at
  runtime, below the validator), the document constructors `parse`/`parse_file` (the latter reads
  any file on disk), and `raw` (exposes the internal IR). Dunder access via string subscripts
  (`x["__builtins__"]`) is also blocked.
- Hybrid `path::expr` mode now requires the explicit `--hybrid` flag. Previously a bare `::`
  anywhere in a query silently activated Python evaluation, so a query string assembled from
  untrusted `.tf` content could execute code. **Breaking:** queries containing `::` without
  `--hybrid` now error (exit 3). Thanks to `p4ck4g3` for the report.

### Changed

- With `force_operation_parentheses`, a negative number nested in an operation is parenthesised
  whatever its length: `2 * -42` and `2 * -4.5` now give `2 * (-42)` and `2 * (-4.5)`, as `2 * -4`
  already did. Thanks, @thekuddlekoala
  ([#377](https://github.com/amplify-education/python-hcl2/pull/377))
- The `regex` package is no longer a dependency; `lark` is the only runtime requirement.
  Thanks, @livingstaccato ([#346](https://github.com/amplify-education/python-hcl2/pull/346))
- A heredoc written as a function argument or an operand now loads as the heredoc itself:
  `upper(<<EOF\nfoo\nEOF\n)` gives `${upper(<<EOF\nfoo\nEOF\n)}` rather than
  `${upper("<<EOF\nfoo\nEOF")}`, which `dumps` wrote as a multi-line quoted string that Terraform
  rejects. **This changes the default output** for any document with a heredoc inside an expression;
  a heredoc that is a whole attribute value is unchanged. Thanks, @livingstaccato
  ([#338](https://github.com/amplify-education/python-hcl2/issues/338))
- With `force_operation_parentheses`, a negative number that is not an operand stays a number: a
  standalone `-4`, a list element or an object value loads as `-4`, as it does without the option,
  instead of `"${-4}"`. Only an operand, as in `2 * (-4)`, is parenthesised.
  ([#385](https://github.com/amplify-education/python-hcl2/pull/385))

### Fixed

- `hq` `select()` on a block compares an attribute's value: `.count > 2` raised a `TypeError` and
  `.count == 3`, `.ami | test("^ami-[0-9]+")` and `.ami | startswith("ami-")` matched nothing,
  because the accessor gave the whole `{"ami": ...}` mapping. Thanks, @1AbdullahButt
  ([#372](https://github.com/amplify-education/python-hcl2/pull/372))
- `hq` honours `~` and `[select(...)]` on a path segment that matches a block label, as in the
  documented `resource.aws_instance~[select(.ami | test("^ami-[0-9]+"))]`: the predicate was ignored
  and every block matched, and `~` did not skip the remaining labels. Thanks, @1AbdullahButt
  ([#373](https://github.com/amplify-education/python-hcl2/pull/373))
- The documented `Builder` example ("Building HCL from scratch") produces valid Terraform: its
  `tags` map and string values came out unquoted. Thanks, @princsh
  ([#301](https://github.com/amplify-education/python-hcl2/issues/301))
- `dumps` no longer raises `AttributeError` when an object inside an expression has an operation as a
  value, as in `merge({ a = var.b ? 1 : 2 }, var.c)` or `jsonencode({ a = var.b == "x" })`.
  Thanks, @JakeStabTavern ([#376](https://github.com/amplify-education/python-hcl2/pull/376))
- `hq` now accepts the jq-style `.[*]`, `.[N]` and `.[select(...)]` after a recursive-descent
  segment too: `*..function_call:*.[*]` failed with `Invalid path segment: '[*]'`. Thanks,
  @youdie006 ([#374](https://github.com/amplify-education/python-hcl2/pull/374))
- A subtraction written without a space after the minus parses whatever the length of the number.
  `32-20`, `var.x -10` and `32-1.5` raised `UnexpectedToken`, and `-1-2.5` raised `ValueError`, while
  `32-2` and `32 - 20` worked. Thanks, @thekuddlekoala
  ([#377](https://github.com/amplify-education/python-hcl2/pull/377))
- Stacked unary operators such as `!!var.x` and `!-1` parse. Thanks, @thekuddlekoala
  ([#377](https://github.com/amplify-education/python-hcl2/pull/377))
- Reconstructing a parsed document (`parse_to_tree` → `transform` → `reconstruct`) keeps the space before
  an inline `#` or `//` comment and the indentation of the line after a `#` or `//` comment:
  `foo = "bar" # Foo` came back as `foo = "bar"# Foo` and the next line lost its indentation.
  Thanks, @sujal712 ([#278](https://github.com/amplify-education/python-hcl2/issues/278))
- With `strip_string_quotes`, `$${` and `%%{` resolve to the literal `${` and `%{` they escape, in
  quoted strings and heredocs: `"$${esc}"` gives `${esc}`, as Terraform evaluates it, not `$${esc}`.
  Thanks, @livingstaccato ([#336](https://github.com/amplify-education/python-hcl2/issues/336))
- `strings_to_heredocs` resolves every escape the reader does when writing a heredoc body; `\t`,
  `\uNNNN` and `\UNNNNNNNN` were written into the body as literal backslash sequences. Thanks,
  @livingstaccato ([#329](https://github.com/amplify-education/python-hcl2/issues/329))
- Escapes are no longer added or resolved inside `${...}`, which is expression source: a flattened
  heredoc holding `${upper("a")}` came back as `"${upper(\"a\")}"`, which Terraform rejects, and
  `dumps` wrote `"a \"${"b"}\" c"` back as `"a \${"b"}\" c"`. Thanks, @livingstaccato
  ([#339](https://github.com/amplify-education/python-hcl2/issues/339))
- An interpolation in a quoted string may carry a strip marker (`"a ${~ "b"} c"`); it raised
  `UnexpectedToken`. Thanks, @livingstaccato
  ([#346](https://github.com/amplify-education/python-hcl2/pull/346))
- `dumps` writes a heredoc inside a list or an object (`<<` and `<<-`) so that it ends its own line:
  it wrote `EOF,`, which closes nothing, so the output did not parse here or in
  Terraform. Inside an object the line break is the separator, since Terraform rejects a comma at
  the start of a line there. Thanks, @livingstaccato
  ([#338](https://github.com/amplify-education/python-hcl2/issues/338))
- `heredocs_to_strings` writes a heredoc's value as a quoted string: `<<EOT\nhello\nEOT` becomes
  `"hello\n"`. It quoted the heredoc's own source, markers and line breaks included, which OpenTofu
  rejects as an invalid multi-line string. A heredoc with no quoted spelling -- a `${...}` that runs
  across lines, or a `~` strip marker -- stays a heredoc. Thanks, @livingstaccato
  ([#337](https://github.com/amplify-education/python-hcl2/issues/337))
- `preserve_heredocs=False` leaves a heredoc unflattened when no quoted string can hold it -- a
  `${...}` that runs across lines, or a `~` strip marker -- and returns it as `preserve_heredocs=True`
  does. It wrote a multi-line quoted string that neither Terraform nor this library could read back.
  A `<<-` heredoc's margin no longer counts lines that begin inside a `${...}`. Thanks,
  @livingstaccato ([#347](https://github.com/amplify-education/python-hcl2/issues/347))
- `hq` respects quoted strings and nested parentheses when splitting paths, `select()` brackets,
  pipelines and `{...}` fields: `resource[select(.name == "a)]b")]` and `a..b[select(.c == "x].y")]`
  no longer split inside the string, `"x.[]y"` is no longer rewritten to `"x[*]y"`, and a string
  ending in an escaped backslash no longer swallows the `|` after it. Thanks, @deadmigisnow
  ([#386](https://github.com/amplify-education/python-hcl2/pull/386))
- `hq --diff` and `jsontohcl2 --semantic-diff` tell booleans from numbers: `true` -> `1` and
  `false` -> `0` reported no difference. `hq --diff --json` keeps a `null` value as `"left": null` or
  `"right": null` instead of dropping the key. Thanks, @deadmigisnow
  ([#389](https://github.com/amplify-education/python-hcl2/pull/389))
- `hq` `select()` predicates work on list values: `.ports[0] == 80`,
  `.tags.list[0] | startswith("web")` and `any(.items; ...)` / `all(.items; ...)` on a list
  attribute matched nothing, and `all()` over an empty list was false. Negative indices such as
  `.ports[-1]` work too, and string functions strip the quotes from a nested string value as they
  do from a top-level one. Thanks, @deadmigisnow
  ([#390](https://github.com/amplify-education/python-hcl2/pull/390))

## \[8.3.0\] - 2026-12-16

### Added

- Python 3.15 is now tested and declared as supported.
  ([#368](https://github.com/amplify-education/python-hcl2/pull/368))
- `BlockView.start_line` and `BlockView.end_line` expose a block's line span in the query API and
  `hq` (`hq 'resource[*] | .start_line' main.tf`); both are `None` for a deserialized tree. Thanks,
  @livingstaccato ([#333](https://github.com/amplify-education/python-hcl2/pull/333))

### Changed

- Dropped support for Python 3.8 and 3.9, which reached end of life in October 2024 and October 2025.
  The minimum supported version is now 3.10; installs on 3.8 and 3.9 keep resolving to 8.2.x.
  ([#367](https://github.com/amplify-education/python-hcl2/pull/367))
- Flattened heredocs (`preserve_heredocs=False`) now return the value Terraform evaluates: the body
  keeps the newline that ends its last line (`<<EOT\nline\nEOT` gives `"line\n"`, not `"line"`),
  `<<-` dedents bodies indented with tabs or other whitespace, and a carriage return is written as
  `\r`. The default (`preserve_heredocs=True`) output is unchanged. Thanks, @livingstaccato
  ([#335](https://github.com/amplify-education/python-hcl2/pull/335))
- `__start_line__` and `__end_line__` are now reserved key names, like `__is_block__`: when a block
  body carries both as integers, `dumps` reads them as `with_meta` metadata and drops them, so a
  block attribute with either name no longer survives `dumps(loads(...))` in that case.
  ([#333](https://github.com/amplify-education/python-hcl2/pull/333))
- The query views' `blocks()`, `attributes()` and `attribute()` are annotated with the concrete
  `BlockView` / `AttributeView` they return, and `BlockView.body` with `BodyView`; runtime behaviour
  is unchanged. Under a type checker, `views: List[NodeView] = doc.blocks()` no longer type-checks
  (`List` is invariant); drop or narrow the annotation, or use `Sequence[NodeView]`. Thanks,
  @livingstaccato ([#332](https://github.com/amplify-education/python-hcl2/pull/332))
- Removed the unused `TemplateStringRule.inner_value` property.
  ([#370](https://github.com/amplify-education/python-hcl2/pull/370))
- The `lark` requirement now uses the compatible-release form (`lark~=1.1`), widening the floor from
  1.1.5 to 1.1 while keeping the `<2.0` ceiling.
  ([#363](https://github.com/amplify-education/python-hcl2/pull/363))

### Fixed

- `force_operation_parentheses` now also adds parentheses inside an expression that is already
  parenthesised: `(b + c * d)` came back unchanged instead of as `(b + (c * d))`. Thanks,
  @livingstaccato ([#342](https://github.com/amplify-education/python-hcl2/issues/342))
- A `for` expression whose value is a numeric literal (`[for x in var.y : 1]`) no longer raises
  `TypeError` during parsing. Thanks, @mayankdhingra02
  ([#364](https://github.com/amplify-education/python-hcl2/issues/364))
- `with_meta` (and `hcl2tojson --with-meta`) emits `__start_line__` and `__end_line__` on blocks
  again, as in v7; since v8 the option had no effect. The deserializer treats the two keys as
  metadata only on a block body that carries both as integers. Thanks, @livingstaccato
  ([#291](https://github.com/amplify-education/python-hcl2/issues/291))
- Reconstructing a parsed document directly (`parse_to_tree` → `transform` → `reconstruct`) no
  longer inserts a space after the opening bracket of a single-line `for` expression
  (`[ for x in y : x]`). ([#369](https://github.com/amplify-education/python-hcl2/pull/369))
- With `strip_string_quotes`, a heredoc used inside an expression (`upper(<<E ... E)`) and a string
  literal inside a template directive (`%{ if x == "y" }`) keep their quotes, instead of turning
  into references to undeclared variables. Thanks, @livingstaccato
  ([#340](https://github.com/amplify-education/python-hcl2/issues/340),
  [#341](https://github.com/amplify-education/python-hcl2/issues/341))
- A parenthesised expression serializes what it wraps as HCL rather than as a Python value:
  `(true)` came back as `${(True)}` and `(null)` as `${(None)}`. Thanks, @livingstaccato
  ([#350](https://github.com/amplify-education/python-hcl2/pull/350))
- `hq` now accepts the jq-style spellings `.[select(...)]`, `.[*]`, and `.[N]` after a path
  segment. A trailing `.` immediately before a bracket was treated as a segment separator, so
  `module.[select(...)]` failed with `Invalid segment name before [select(): ''` while
  `module[select(...)]` and the literal `.[]` alias already worked. Thanks, @tonycoder-hub
  ([#290](https://github.com/amplify-education/python-hcl2/issues/290))
- A heredoc closing marker followed by trailing whitespace (`EOF  `) now closes the heredoc, as it
  does in Terraform. Previously the heredoc ran on and the parse failed at an unrelated line. A body
  line holding only the delimiter plus whitespace therefore now ends the heredoc. Thanks,
  @livingstaccato ([#343](https://github.com/amplify-education/python-hcl2/issues/343))
- `strings_to_heredocs` (`jsontohcl2 --strings-to-heredocs`) writes heredocs that evaluate to the
  original string: it no longer adds a line to the body, keeps a value quoted when no heredoc can
  express it (no trailing newline, or a lone carriage return), and picks a numbered delimiter when
  the body contains an `EOF` line. Thanks, @livingstaccato
  ([#330](https://github.com/amplify-education/python-hcl2/issues/330))

## \[8.2.0\] - 2026-11-09

### Changed

- **Breaking for direct `cli.*` imports.** The CLI modules moved from a top-level `cli` package
  to `hcl2.cli`, so installing python-hcl2 no longer claims the generic top-level `cli` name.
  Since 8.0 the distribution installed `cli/` into `site-packages`, where it collided with
  projects that have a top-level `cli` package of their own and made their `cli.*` imports
  resolve to the wrong module. The `hcl2tojson`, `jsontohcl2`, and `hq` commands and
  `python -m hcl2` are unaffected; only code importing `cli.hcl_to_json`, `cli.json_to_hcl`,
  `cli.hq`, or `cli.helpers` needs to add the `hcl2.` prefix. No compatibility shim ships,
  because a shim would still occupy the colliding name.
  ([#359](https://github.com/amplify-education/python-hcl2/pull/359))
- The redundant `cli/py.typed` marker is gone; `hcl2/py.typed` already covers `hcl2.cli`.
  ([#359](https://github.com/amplify-education/python-hcl2/pull/359))
- **Breaking for direct `hcl2.utils.SerializationContext` users.** The context is now a frozen
  dataclass and `SerializationContext.modify()` is removed. Use `context.replace(...)` to derive
  a child context; subclasses must also be declared `@dataclass(frozen=True)`.
  ([#344](https://github.com/amplify-education/python-hcl2/issues/344))
- `StartRule`, `BodyRule`, `BlockRule` and `AttributeRule` now pass a caller-supplied
  `SerializationContext` down to their children instead of discarding it, so a non-default
  context (e.g. `inside_dollar_string=True`) passed to `StartRule.serialize()` now changes the
  output.

### Added

- Python 3.14 is now tested and declared as supported. No source changes were needed; the full
  suite passes on 3.14 as-is.
  ([#360](https://github.com/amplify-education/python-hcl2/pull/360))

### Fixed

- Concurrent `load`/`loads` calls no longer corrupt each other's results. All rules shared one
  default `SerializationContext` that was mutated in place during serialization, so a tuple or
  object parsed in one thread could come back as its inline HCL source (`'[1, 2, 3]'`) instead
  of a list or dict, with no error raised. The context is now immutable, which also makes a
  caller-supplied context safe to share across threads.
  ([#327](https://github.com/amplify-education/python-hcl2/issues/327),
  [#344](https://github.com/amplify-education/python-hcl2/issues/344))

## \[8.1.4\] - 2026-09-08

### Fixed

- Parse blocks whose type or unquoted label is an HCL keyword, such as the `in` block in Snowflake's `snowflake_schemas` data source. HCL reserves no keywords, so all are now accepted as block labels. Diagnosed independently in [#355](https://github.com/amplify-education/python-hcl2/pull/355). ([#357](https://github.com/amplify-education/python-hcl2/pull/357))
- Parse keyword-named *object* keys reliably, fixing a regression of [#148](https://github.com/amplify-education/python-hcl2/issues/148). A key such as `in` parsed only where the lexer fell back to `NAME`, so its separator and position decided whether the file parsed. ([#357](https://github.com/amplify-education/python-hcl2/pull/357))

## \[8.1.3\] - 2026-08-26

Several fixes below change the values `loads()` returns for input that already
parsed without error in 8.1.x — negative integer literals, both
`strip_string_quotes` behaviours, and the two heredoc body fixes. The previous
result was a bug in each case, so this stays a patch release; re-check your
expectations if you built around the old values.

### Fixed

- Restore `py.typed` marker so type checkers recognize `hcl2` (and `cli`) as typed packages. ([#299](https://github.com/amplify-education/python-hcl2/pull/299))
- Parse heredocs with an empty body again. A marker immediately followed by its closing delimiter failed to match, and the lexer then ran on to a later delimiter, silently absorbing the attributes in between. Thanks, @livingstaccato ([#312](https://github.com/amplify-education/python-hcl2/pull/312))
- Negative integer literals load as numbers again instead of `${-N}` expression strings, matching negative floats and the pre-8.x behaviour. Thanks, @livingstaccato ([#311](https://github.com/amplify-education/python-hcl2/pull/311))
- `strip_string_quotes` no longer unquotes string literals nested inside expressions, which produced invalid HCL such as `${upper(x)}` from `upper("x")`. Thanks, @livingstaccato ([#313](https://github.com/amplify-education/python-hcl2/pull/313))
- `strip_string_quotes` now resolves escape sequences, so the values it yields match what the option documents. Escapes naming a codepoint outside the Unicode range, or a lone surrogate, are preserved verbatim rather than raising. Thanks, @livingstaccato ([#313](https://github.com/amplify-education/python-hcl2/pull/313))
- Parse files with CRLF (`\r\n`) line endings, including heredocs. A `\r` acting as part of a line ending is ignored, so a CRLF file reconstructs with LF endings; a `\r` that is content — inside a quoted string or a heredoc body — is preserved. Thanks, @agu2347 ([#317](https://github.com/amplify-education/python-hcl2/pull/317))
- Flattened heredoc bodies keep their trailing blank lines and trailing spaces instead of being right-stripped away, for both `<<MARKER` and `<<-MARKER`. The closing marker line's own indentation is still removed, and a blank line no longer cancels the `<<-` dedent. Thanks, @agu2347 ([#318](https://github.com/amplify-education/python-hcl2/pull/318))
- Parse heredocs whose delimiter is a single character, such as `<<E`. The spec defines the delimiter as an Identifier, which permits one character. ([#323](https://github.com/amplify-education/python-hcl2/pull/323))
- `preserve_heredocs=False` combined with `strip_string_quotes` now returns the heredoc body as a plain multi-line string instead of escaping every newline to a literal `\n`. The escaping is still applied to the quoted source form produced without `strip_string_quotes`. ([#324](https://github.com/amplify-education/python-hcl2/pull/324))

## \[8.1.2\] - 2026-04-10

### Fixed

- `true`, `false`, and `null` now serialize to native JSON types instead of strings. ([#293](https://github.com/amplify-education/python-hcl2/issues/293))

## \[8.1.1\] - 2026-04-07

### Added

- v7-to-v8 migration guide and absolute GitHub links in README docs table. ([#287](https://github.com/amplify-education/python-hcl2/pull/287))

## \[8.1.0\] - 2026-04-07

### Added

- Full architecture overhaul: bidirectional HCL2 ↔ JSON pipeline with typed rule classes. ([#203](https://github.com/amplify-education/python-hcl2/pull/203))
- `hq` read-only query CLI for HCL2 files ([#277](https://github.com/amplify-education/python-hcl2/pull/277))
- Agent-friendly conversion CLIs: `hcl2tojson` and `jsontohcl2` ([#274](https://github.com/amplify-education/python-hcl2/pull/274))
- Add template directives support (`%{if}`, `%{for}`) in quoted strings ([#276](https://github.com/amplify-education/python-hcl2/pull/276))
- Support loading comments ([#134](https://github.com/amplify-education/python-hcl2/issues/134))
- CLAUDE.md ([#260](https://github.com/amplify-education/python-hcl2/pull/260))

### Fixed

- Ternary with strings parse error ([#55](https://github.com/amplify-education/python-hcl2/issues/55))
- "No terminal matches '|' in the current parser context" when parsing multi-line conditional ([#142](https://github.com/amplify-education/python-hcl2/issues/142))
- reverse_transform not working with object-type variables ([#231](https://github.com/amplify-education/python-hcl2/issues/231))
- reverse_transform not handling nested functions ([#235](https://github.com/amplify-education/python-hcl2/issues/235))
- `writes` omits quotes around map keys with `/` ([#236](https://github.com/amplify-education/python-hcl2/issues/236))
- Operator precedence bug ([#248](https://github.com/amplify-education/python-hcl2/issues/248))
- Empty string dictionary keys can't be parsed twice ([#249](https://github.com/amplify-education/python-hcl2/issues/249))
- jsonencode not deserialized correctly ([#250](https://github.com/amplify-education/python-hcl2/issues/250))
- Literal string "string" incorrectly quoted ([#251](https://github.com/amplify-education/python-hcl2/issues/251))
- Interpolation literals added to locals/variables in maps ([#252](https://github.com/amplify-education/python-hcl2/issues/252))
- Object literal expression can't be serialized ([#253](https://github.com/amplify-education/python-hcl2/issues/253))
- Heredocs should interpret backslash literally ([#262](https://github.com/amplify-education/python-hcl2/issues/262))
- Parsing a multi-line multi-conditional expression causes exception — Unexpected token Token('QMARK', '?') ([#269](https://github.com/amplify-education/python-hcl2/issues/269))
- Parsing error for multiline binary operators ([#246](https://github.com/amplify-education/python-hcl2/pull/246))

### Changed

- Updated package metadata: development status, dropped Python 3.7 support. ([#263](https://github.com/amplify-education/python-hcl2/pull/263))

## \[7.3.1\] - 2025-07-24

### Fixed

- Updated pyproject.toml dependencies. Thanks, @kkorlyak ([#244](https://github.com/amplify-education/python-hcl2/pull/244))

## \[7.3.0\] - 2025-07-23

### Fixed

- Issue parsing interpolations and escaped interpolations in a single string. ([#239](https://github.com/amplify-education/python-hcl2/pull/239))

## \[7.2.1\] - 2025-05-16

### Fixed

- More robust escaping for special characters. Thanks, @eranor ([#224](https://github.com/amplify-education/python-hcl2/pull/224))
- Issue parsing interpolation string as an object key ([#232](https://github.com/amplify-education/python-hcl2/pull/232))

## \[7.2.0\] - 2025-04-24

### Added

- Possibility to parse deeply nested interpolations (formerly a Limitation), Thanks again, @weaversam8 ([#223](https://github.com/amplify-education/python-hcl2/pull/223))

### Fixed

- Issue parsing ellipsis in a separate line within `for` expression ([#221](https://github.com/amplify-education/python-hcl2/pull/221))
- Issue parsing inline expression as an object key; **see Limitations in README.md** ([#222](https://github.com/amplify-education/python-hcl2/pull/222))
- Preserve literals of e-notation floats in parsing and reconstruction. Thanks, @eranor ([#226](https://github.com/amplify-education/python-hcl2/pull/226))

## \[7.1.0\] - 2025-04-10

### Added

- `hcl2.builder.Builder` - nested blocks support ([#214](https://github.com/amplify-education/python-hcl2/pull/214))

### Fixed

- Issue parsing parenthesesed identifier (reference) as an object key ([#212](https://github.com/amplify-education/python-hcl2/pull/212))
- Issue discarding empty lists when transforming python dictionary into Lark Tree ([#216](https://github.com/amplify-education/python-hcl2/pull/216))

## \[7.0.1\] - 2025-03-31

### Fixed

- Issue parsing dot-accessed attribute as an object key ([#209](https://github.com/amplify-education/python-hcl2/pull/209))

## \[7.0.0\] - 2025-03-27

### Added

- `Limitations` section to README.md ([#200](https://github.com/amplify-education/python-hcl2/pull/200))

### Fixed

- Issue handling heredoc with delimiter within text itself ([#194](https://github.com/amplify-education/python-hcl2/pull/194))
- Various issues with parsing object elements ([#197](https://github.com/amplify-education/python-hcl2/pull/197))
- Dictionary -> hcl2 reconstruction of `null` values ([#198](https://github.com/amplify-education/python-hcl2/pull/198))
- Inaccurate parsing of `null` values in some cases ([#206](https://github.com/amplify-education/python-hcl2/pull/206))
- Missing parenthesis in arithemetic expressions ([#194](https://github.com/amplify-education/python-hcl2/pull/199))
- Noticeable overhead when loading hcl2.reconstructor module ([#202](https://github.com/amplify-education/python-hcl2/pull/202))
- Escaped string interpolation (e.g. `"$${aws:username}"`) parsing ([#200](https://github.com/amplify-education/python-hcl2/pull/200))

### Removed

- Support for parsing interpolations nested more than 2 times (known-issue) ([#200](https://github.com/amplify-education/python-hcl2/pull/200))

## \[6.1.1\] - 2025-02-13

### Fixed

- `DictTransformer.to_tf_inline` - handle float type. ([#188](https://github.com/amplify-education/python-hcl2/pull/188))

## \[6.1.0\] - 2025-01-24

### Fixed

- fix e-notation and negative numbers literals. ([#182](https://github.com/amplify-education/python-hcl2/pull/182))
- fix parsing of `null`.  ([#184](https://github.com/amplify-education/python-hcl2/pull/184))
- DictTransformer - do not wrap type literals into `${` and `}`. ([#186](https://github.com/amplify-education/python-hcl2/pull/186))

## \[6.0.0\] - 2025-01-15

### Added

- Support full reconstruction of HCL from Python structures. Thanks, @weaversam8, @Nfsaavedra ([#177](https://github.com/amplify-education/python-hcl2/pull/177))

## \[5.1.1\] - 2024-10-15

### Added

- fix `tree-to-hcl2-reconstruction.md` URL in README.md ([#175](https://github.com/amplify-education/python-hcl2/pull/175))

## \[5.1.0\] - 2024-10-15

### Added

- support python 3.13 ([#170](https://github.com/amplify-education/python-hcl2/pull/170))
- add section about Tree->HCL2 reconstruction to the README.md ([#174](https://github.com/amplify-education/python-hcl2/pull/174))

## \[5.0.0\] - 2024-10-07

### Added

- Support full reconstruction of HCL from parse tree. Thanks, @weaversam8 ([#169](https://github.com/amplify-education/python-hcl2/pull/169))

## \[4.3.5\] - 2024-08-06

### Added

- additional test coverage ([#165](https://github.com/amplify-education/python-hcl2/pull/165))
- fix: Add support for attributes named "in". Thanks, @elisiariocouto ([#164](https://github.com/amplify-education/python-hcl2/pull/164))
- fix: add "for" attribute identifier. Thanks, @zhcli ([#167](https://github.com/amplify-education/python-hcl2/pull/167))
- allow `if` and `for_each` keywords to be used as identifiers ([#168](https://github.com/amplify-education/python-hcl2/pull/168))

### Added

## \[4.3.4\] - 2024-06-12

### Added

- fix codacy badge ([#157](https://github.com/amplify-education/python-hcl2/pull/157))
- Fix MANIFEST.in and/or Python dependency filename(s) ([#161](https://github.com/amplify-education/python-hcl2/pull/161))
- adds support for provider functions. Thanks, @lkwg82 ([#162](https://github.com/amplify-education/python-hcl2/pull/162))

## \[4.3.3\] - 2024-03-27

### Added

- Support for Python 3.12 ([#153](https://github.com/amplify-education/python-hcl2/pull/153))

## \[4.3.2\] - 2023-05-24

### Added

- Support for the conditional inside the nested locals without parentheses ([#138](https://github.com/amplify-education/python-hcl2/pull/129))

## \[4.3.1\] - 2023-05-02

### Added

- Support for the braces in the next line. Thanks @rout39574 ([#129](https://github.com/amplify-education/python-hcl2/pull/129))
- Support for the ternary multi-line expression. Thanks @seksham ([#128](https://github.com/amplify-education/python-hcl2/pull/128))

## \[4.3.0\] - 2022-01-16

### Added

- Add tests for multiline comments inside a tuple ([#118](https://github.com/amplify-education/python-hcl2/pull/118))
- Add `__begin_line__` and `__end_line__` meta parameters ([#120](https://github.com/amplify-education/python-hcl2/pull/120))
- Add feature to parse comments in function args and list elems ([#119](https://github.com/amplify-education/python-hcl2/pull/119))

### Fixed

- Support empty heredoc and fix catastrophic backtracking issue ([#117](https://github.com/amplify-education/python-hcl2/pull/117))

### Changed

- Use Lark with its cache feature, instead of creating a standalone parser by @erezsh ([#53](https://github.com/amplify-education/python-hcl2/pull/53))
- Refactor tests ([#114](https://github.com/amplify-education/python-hcl2/pull/114))
- Remove pycodestyle, add black, add numerous pre-commit checks ([#115](https://github.com/amplify-education/python-hcl2/pull/115))

## \[4.2.0\] - 2022-12-28

### Added

- Added support of the `lark ≥1.0,<2`. Thanks @KOLANICH ([#100](https://github.com/amplify-education/python-hcl2/pull/100))

### Changed

- Dropped support of the `lark <1.0`.
- Added code improvements

## \[4.1.0\] - 2022-12-27

### Added

- Added support of python 3.11

### Changed

- Moved from setup.py to pyproject.toml. Thanks @KOLANICH ([#98](https://github.com/amplify-education/python-hcl2/pull/98))
- Updated the tox version in github actions to >=4.0.9,\<5.
- Dropped completely python 3.6.

## \[4.0.0\] - 2022-12-14

### Added

- Added PEP improvements
- Added support of python 3.10

### Changed

- Dropped support of python 3.6
- Setup tox-gh-actions
- Migrated from nose to nose2

## \[3.0.5\] - 2022-03-21

### Fixed

- Fixed parsing of for expressions when there is a new line before the colon

## \[3.0.4\] - 2022-02-22

### Added

- Handle nested interpolations. Thanks @arielkru and @matt-land ([#61](https://github.com/amplify-education/python-hcl2/pull/61))

## \[3.0.3\] - 2022-02-20

### Fixed

- Fixed nested splat statements. Thanks @josh-barker ([#80](https://github.com/amplify-education/python-hcl2/pull/80))

## \[3.0.2\] - 2022-02-20

### Fixed

- Fixed an issue of whitespace around for expressions. Thanks @ryanking and @matchaxnb ([#87](https://github.com/amplify-education/python-hcl2/pull/87))

## \[3.0.1\] - 2021-07-15

### Changed

- Included the generated parser in the distribution.

## \[3.0.0\] - 2021-07-14

### Changed

- BREAKING CHANGES: Attributes in blocks are no longer transformed into Python lists. Thanks @raymondbutcher ([#73](https://github.com/amplify-education/python-hcl2/pull/73))

## \[2.0.3\] - 2021-03-04

### Changed

- Skipped more exceptions for un-parsable files. Thanks @tanasegabriel ([#60](https://github.com/amplify-education/python-hcl2/pull/60))

## \[2.0.2\] - 2021-03-04

### Changed

- Allowed empty objects. Thanks @santoshankr ([#59](https://github.com/amplify-education/python-hcl2/pull/59))

## \[2.0.1\] - 2020-12-24

### Changed

- Allowed multiline conditional statements. Thanks @stpierre ([#51](https://github.com/amplify-education/python-hcl2/pull/51))

## \[2.0.0\] - 2020-11-02

### Changed

- Added support for Python 3.9
- Upgraded to Lark parser 0.10

### Fixed

- Fixed errors caused by identifiers named "true", "false", or "null"

## \[1.0.0\] - 2020-09-30

### Changed

- Treat one line blocks the same as multi line blocks.
  This is a breaking change so bumping to 1.0.0 to make sure no one accidentally upgrades to this version
  without being aware of the breaking change.
  Thank you @arielkru ([#35](https://github.com/amplify-education/python-hcl2/pull/35))

## \[0.3.2\] - 2020-09-29

### Changed

- Added support for colon separators in object definitions as specified in the [spec](https://github.com/hashicorp/hcl/blob/hcl2/hclsyntax/spec.md#collection-values)

## \[0.3.1\] - 2020-09-27

### Changed

- Added support for legacy array index notation using dot. Thank you @arielkru ([#36](https://github.com/amplify-education/python-hcl2/pull/36))
