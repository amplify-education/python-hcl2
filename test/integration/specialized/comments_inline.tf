# Leading comment
// Another leading comment
resource "aws_instance" "web" { # after the block's opening brace
  ami = "ami-123" # inline hash comment
  instance_type = "t2.micro" // inline slash comment
  count = 2 /* inline block comment */

  # standalone comment after a blank line
  tags = { # after an object's opening brace
    Name = "web" # inside an object
    Env = "prod"
  }
  ports = [ # after a list's opening bracket
    80, # first port
    443, // second port
  ]
  user_data = templatefile("init.sh", { # inside a call
    port = 80
  })
}

/*
  Multi-line block comment
*/
locals {
  value = 1 # last line comment
}
