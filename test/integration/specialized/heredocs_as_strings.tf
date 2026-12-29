locals {
  simple           = "hello world\n"
  multiline        = "line1\nline2\nline3\n"
  with_quotes      = "say \"hello\"\n"
  with_backslashes = "path\\to\\file\n"
  trimmed          = "indented1\nindented2\n"
  trimmed_mixed    = "line1\n  line2\nline3\n"
  json_content     = "{\"key\": \"value\"}\n"
  empty            = ""
  empty_trimmed    = ""
  blank_line_only  = "\n"
  interp_quotes    = "${upper("a")} \"b\"\n"
  nested_braces    = "${lookup({k = "}"}, "k")}\n"
  escaped_sigil    = "cost $${price} and %%{tag}\n"
  multiline_interp = <<EOF
a ${join(",",
  ["x", "y"])}
EOF
  strip_marker     = <<EOF
%{ for s in ["a", "b"] ~}
- ${s}
%{ endfor ~}
EOF
  in_list          = [
    "item\n",
    "after",
  ]
  in_object        = {
    k = "v\n",
  }
  after_empty      = "still parsed"
}
