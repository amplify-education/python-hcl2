locals {
  tuple_of_objects  = [
    for v in var.list :
    {
      conditional = v.enabled ? 1 : 2,
      binary      = v.a && v.b,
      unary       = !v.c
    }
  ]
  object_of_objects = {
    for k, v in var.map :
    k => {
      conditional = v.enabled ? 1 : 2,
      unary       = -v.size
    }
  }
}
