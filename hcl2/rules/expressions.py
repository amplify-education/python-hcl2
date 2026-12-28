"""Rule classes for HCL2 expressions, conditionals, and binary/unary operations."""

from abc import ABC
from typing import Any, Optional, Tuple, Union

from lark.tree import Meta

from hcl2.rules.abstract import (
    LarkToken,
)
from hcl2.rules.literal_rules import BinaryOperatorRule
from hcl2.rules.tokens import COLON, LPAR, QMARK, RPAR
from hcl2.rules.whitespace import (
    InlineCommentMixIn,
    NewLineOrCommentRule,
)
from hcl2.utils import (
    SerializationContext,
    SerializationOptions,
    to_dollar_string,
    wrap_into_parentheses,
)


class ExpressionRule(InlineCommentMixIn, ABC):
    """Base class for all HCL2 expression rules."""

    @staticmethod
    def lark_name() -> str:
        """?expression is transparent in Lark — subclasses must override."""
        raise NotImplementedError("ExpressionRule.lark_name() must be overridden")

    def __init__(self, children, meta: Optional[Meta] = None, parentheses: bool = False):
        super().__init__(children, meta)
        self._parentheses = parentheses

    def _wrap_into_parentheses(
        self,
        value: str,
        _options=SerializationOptions(),
        context=SerializationContext(),
    ) -> str:
        """Wrap value in parentheses if inside a nested expression."""
        if self._needs_parentheses(context):
            return wrap_into_parentheses(value)
        return value

    def _needs_parentheses(self, context: SerializationContext) -> bool:
        """Whether `force_operation_parentheses` wraps this operation.

        Not when it is already wrapped, nor when it is a top-level expression.
        """
        if context.inside_parentheses:
            return False
        # Look through ExprTermRule wrapper to determine if truly nested
        parent = getattr(self, "parent", None)
        if parent is None:
            return False
        if isinstance(parent, ExprTermRule):
            return isinstance(parent.parent, ExpressionRule)
        return isinstance(parent, ExpressionRule)


class ExprTermRule(ExpressionRule):
    """Rule for expression terms, optionally wrapped in parentheses."""

    _children_layout: Tuple[
        Optional[LPAR],
        Optional[NewLineOrCommentRule],
        ExpressionRule,
        Optional[NewLineOrCommentRule],
        Optional[RPAR],
    ]

    @staticmethod
    def lark_name() -> str:
        """Return the grammar rule name."""
        return "expr_term"

    def __init__(self, children, meta: Optional[Meta] = None):
        parentheses = False
        if (
            isinstance(children[0], LarkToken)
            and children[0].lark_name() == "LPAR"
            and isinstance(children[-1], LarkToken)
            and children[-1].lark_name() == "RPAR"
        ):
            parentheses = True
        else:
            children = [None, *children, None]
        self._insert_optionals(children, [1, 3])
        super().__init__(children, meta, parentheses)

    @property
    def parentheses(self) -> bool:
        """Return whether this term is wrapped in parentheses."""
        return self._parentheses

    @property
    def expression(self) -> ExpressionRule:
        """Return the inner expression."""
        return self._children[2]

    def serialize(self, options=SerializationOptions(), context=SerializationContext()) -> Any:
        """Serialize, handling parenthesized expression wrapping."""
        # The flag answers "did my immediate parent already wrap me" (not "is some
        # ancestor parenthesised"), and what a parenthesised term wraps is
        # expression source, so `(true)` does not come back as Python's `True`.
        inner = context.replace(
            inside_parentheses=self.parentheses,
            inside_dollar_string=self.parentheses or context.inside_dollar_string,
        )
        result = self.expression.serialize(options, inner)

        if self.parentheses:
            result = wrap_into_parentheses(result)
            if not context.inside_dollar_string:
                result = to_dollar_string(result)

        return result


class ConditionalRule(ExpressionRule):
    """Rule for ternary conditional expressions (condition ? true : false)."""

    _children_layout: Tuple[
        ExpressionRule,
        Optional[NewLineOrCommentRule],
        QMARK,
        Optional[NewLineOrCommentRule],
        ExpressionRule,
        Optional[NewLineOrCommentRule],
        COLON,
        Optional[NewLineOrCommentRule],
        ExpressionRule,
    ]

    @staticmethod
    def lark_name() -> str:
        """Return the grammar rule name."""
        return "conditional"

    def __init__(self, children, meta: Optional[Meta] = None):
        self._insert_optionals(children, [1, 3, 5, 7])
        super().__init__(children, meta)

    @property
    def condition(self) -> ExpressionRule:
        """Return the condition expression."""
        return self._children[0]

    @property
    def if_true(self) -> ExpressionRule:
        """Return the true-branch expression."""
        return self._children[4]

    @property
    def if_false(self) -> ExpressionRule:
        """Return the false-branch expression."""
        return self._children[8]

    def serialize(self, options=SerializationOptions(), context=SerializationContext()) -> Any:
        """Serialize to ternary expression string."""
        # Nothing wraps an operand, so whatever wrapped this operation says
        # nothing about them. The wrap check below reads the outer `context`,
        # which describes this result.
        inner = context.replace(inside_dollar_string=True, inside_parentheses=False)
        result = (
            f"{self.condition.serialize(options, inner)} "
            f"? {self.if_true.serialize(options, inner)} "
            f": {self.if_false.serialize(options, inner)}"
        )

        if not context.inside_dollar_string:
            result = to_dollar_string(result)

        if options.force_operation_parentheses:
            result = self._wrap_into_parentheses(result, options, context)

        return result


class BinaryTermRule(ExpressionRule):
    """Rule for the operator+operand portion of a binary operation."""

    _children_layout: Tuple[
        Optional[NewLineOrCommentRule],
        BinaryOperatorRule,
        Optional[NewLineOrCommentRule],
        ExprTermRule,
    ]

    @staticmethod
    def lark_name() -> str:
        """Return the grammar rule name."""
        return "binary_term"

    def __init__(self, children, meta: Optional[Meta] = None):
        self._insert_optionals(children, [0, 2])
        super().__init__(children, meta)

    @property
    def binary_operator(self) -> BinaryOperatorRule:
        """Return the binary operator."""
        return self._children[1]

    @property
    def expr_term(self) -> ExprTermRule:
        """Return the right-hand operand."""
        return self._children[3]

    def serialize(self, options=SerializationOptions(), context=SerializationContext()) -> Any:
        """Serialize to 'operator operand' string."""
        op_str = self.binary_operator.serialize(options, context)
        term_str = self.expr_term.serialize(options, context)
        return f"{op_str} {term_str}"


class BinaryOpRule(ExpressionRule):
    """Rule for complete binary operations (lhs operator rhs)."""

    _children_layout: Tuple[
        ExprTermRule,
        BinaryTermRule,
        Optional[NewLineOrCommentRule],
    ]

    def __init__(self, children, meta: Optional[Meta] = None):
        self._insert_optionals(children, [2])
        super().__init__(children, meta)

    @staticmethod
    def lark_name() -> str:
        """Return the grammar rule name."""
        return "binary_op"

    @property
    def expr_term(self) -> ExprTermRule:
        """Return the left-hand operand."""
        return self._children[0]

    @property
    def binary_term(self) -> BinaryTermRule:
        """Return the binary term (operator + right-hand operand)."""
        return self._children[1]

    @property
    def _trailing_nl(self) -> Optional[NewLineOrCommentRule]:
        """Return the trailing new_line_or_comment child, if present."""
        child = self._children[2]
        if isinstance(child, NewLineOrCommentRule):
            return child
        return None

    def inline_comments(self):
        """Collect inline comments, excluding absorbed body-level comments."""
        trailing = self._trailing_nl
        result = []
        for child in self._children:
            if isinstance(child, NewLineOrCommentRule):
                # Trailing NL_OR_COMMENT with a leading newline contains
                # body-level comments absorbed by the grammar, not inline ones.
                if child is trailing and not child.is_inline:
                    continue
                comments = child.to_list()
                if comments is not None:
                    result.extend(comments)
            elif isinstance(child, InlineCommentMixIn):
                result.extend(child.inline_comments())
        return result

    def absorbed_comments(self):
        """Return body-level comments absorbed into the trailing NL_OR_COMMENT."""
        trailing = self._trailing_nl
        if trailing is not None and not trailing.is_inline:
            return trailing.to_list() or []
        return []

    def serialize(self, options=SerializationOptions(), context=SerializationContext()) -> Any:
        """Serialize to 'lhs operator rhs' string."""
        inner = context.replace(inside_dollar_string=True, inside_parentheses=False)
        lhs = self.expr_term.serialize(options, inner)
        operator = str(self.binary_term.binary_operator.serialize(options, inner)).strip()
        rhs = self.binary_term.expr_term.serialize(options, inner)

        result = f"{lhs} {operator} {rhs}"

        if not context.inside_dollar_string:
            result = to_dollar_string(result)

        if options.force_operation_parentheses:
            result = self._wrap_into_parentheses(result, options, context)
        return result


class UnaryOpRule(ExpressionRule):
    """Rule for unary operations (e.g. negation, logical not)."""

    _children_layout: Tuple[LarkToken, Union[ExprTermRule, "UnaryOpRule"]]

    @staticmethod
    def lark_name() -> str:
        """Return the grammar rule name."""
        return "unary_op"

    @property
    def operator(self) -> str:
        """Return the unary operator string."""
        return str(self._children[0])

    @property
    def expr_term(self):
        """Return the operand."""
        return self._children[1]

    def serialize(self, options=SerializationOptions(), context=SerializationContext()) -> Any:
        """Serialize to 'operator operand' string."""
        inner = context.replace(inside_dollar_string=True, inside_parentheses=False)
        operator = self.operator.rstrip()
        operand = self.expr_term.serialize(options, inner)
        result = f"{operator}{operand}"

        if not context.inside_dollar_string:
            # A negated numeric literal is a number, not an expression. The
            # lexer splits `-3` into MINUS and INT_LITERAL because MINUS is also
            # the binary operator (`1 -3` must stay a subtraction), so negative
            # numbers arrive here rather than as a single token. Recombining
            # them keeps `-3` an int and `-3.5` a float. A bare number cannot
            # carry parentheses, so a negation that force_operation_parentheses
            # would wrap keeps the expression form.
            wrapped = options.force_operation_parentheses and self._needs_parentheses(context)
            negated = None if wrapped else self._negate_numeric_literal(operator, operand)
            if negated is not None:
                return negated
            result = to_dollar_string(result)

        if options.force_operation_parentheses:
            result = self._wrap_into_parentheses(result, options, context)

        return result

    @staticmethod
    def _negate_numeric_literal(operator: str, operand: Any) -> Optional[Union[int, float]]:
        """Return the negated value when this is `-` applied to a number.

        Returns None when the operation is anything else, so that the caller
        falls back to the `${...}` expression form: `-var.x` has no literal
        value, `!flag` is not arithmetic, and a scientific-notation operand
        serializes to a string when `preserve_scientific_notation` is set.
        """
        if operator != "-":
            return None
        if isinstance(operand, bool) or not isinstance(operand, (int, float)):
            return None
        return -operand
