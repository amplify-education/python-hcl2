locals {
  simple           = <<EOF
hello world
EOF
  multiline        = <<EOF
line1
line2
line3
EOF
  with_quotes      = <<EOF
say "hello"
EOF
  with_backslashes = <<EOF
path\to\file
EOF
  trimmed          = <<EOF
indented1
indented2
EOF
  trimmed_mixed    = <<EOF
line1
  line2
line3
EOF
  json_content     = <<EOF
{"key": "value"}
EOF
  empty            = ""
  empty_trimmed    = ""
  blank_line_only  = <<EOF

EOF
  interp_quotes    = <<EOF
${upper("a")} "b"
EOF
  nested_braces    = <<EOF
${lookup({k = "}"}, "k")}
EOF
  escaped_sigil    = <<EOF
cost $${price} and %%{tag}
EOF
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
    <<EOF
item
EOF
,
    "after",
  ]
  in_object        = {
    k = <<EOF
v
EOF
  }
  after_empty      = "still parsed"
}
