variable "object" {
  type = object({
    key   = string,
    value = string
  })
}


variable "nested" {
  type = map(object({
    name    = string,
    enabled = bool
  }))
}


variable "multi_arg" {
  default = merge({
    a = 1,
    b = 2
  }, {
    c = 3
  })
}


variable "operations" {
  default = merge({
    conditional = var.a ? 1 : 2,
    binary      = var.a && var.b,
    unary       = !var.a,
    nested      = {
      d = 1
    }
  }, var.c)
}


variable "encoded" {
  default = jsonencode({
    equal = var.env == "prod"
  })
}
