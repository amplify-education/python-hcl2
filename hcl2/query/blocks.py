"""BlockView facade."""

from typing import Any, List, Optional

from hcl2.const import COMMENTS_KEY
from hcl2.query._base import NodeView, register_view
from hcl2.query.attributes import AttributeView
from hcl2.rules.abstract import LarkElement
from hcl2.rules.base import BlockRule
from hcl2.rules.literal_rules import IdentifierRule
from hcl2.rules.strings import StringRule
from hcl2.utils import SerializationOptions


def _meta_line(node: BlockRule, attribute: str) -> Optional[int]:
    """Read a line number off a block's lark ``Meta``, or None when it has none.

    A tree built by the deserializer rather than the parser carries an empty
    ``Meta``, whose line attributes do not exist at all.
    """
    meta = node.meta
    if meta.empty:
        return None
    line: int = getattr(meta, attribute)
    return line


def _label_to_str(label) -> str:
    """Convert a block label (IdentifierRule or StringRule) to a plain string."""
    if isinstance(label, IdentifierRule):
        return label.serialize()
    if isinstance(label, StringRule):
        raw = label.serialize()
        # Strip surrounding quotes
        if isinstance(raw, str) and len(raw) >= 2 and raw[0] == '"' and raw[-1] == '"':
            return raw[1:-1]
        return str(raw)
    return str(label.serialize())


@register_view(BlockRule)
class BlockView(NodeView):
    """View over an HCL2 block (BlockRule)."""

    def __init__(
        self,
        node: LarkElement,
        adjacent_comments: Optional[List[dict]] = None,
    ):
        super().__init__(node)
        self._adjacent_comments = adjacent_comments

    @property
    def block_type(self) -> str:
        """Return the block type (first label) as a plain string."""
        node: BlockRule = self._node  # type: ignore[assignment]
        return _label_to_str(node.labels[0])

    @property
    def labels(self) -> List[str]:
        """Return all labels as plain strings."""
        node: BlockRule = self._node  # type: ignore[assignment]
        return [_label_to_str(lbl) for lbl in node.labels]

    @property
    def name_labels(self) -> List[str]:
        """Return labels after the block type (labels[1:]) as plain strings."""
        return self.labels[1:]

    @property
    def start_line(self) -> Optional[int]:
        """Return the line the block opens on, or None if it has no position.

        The same number ``with_meta`` reports as ``__start_line__``, without
        serializing the block to get at it.
        """
        node: BlockRule = self._node  # type: ignore[assignment]
        return _meta_line(node, "line")

    @property
    def end_line(self) -> Optional[int]:
        """Return the line the block closes on, or None if it has no position."""
        node: BlockRule = self._node  # type: ignore[assignment]
        return _meta_line(node, "end_line")

    @property
    def body(self) -> "BodyView":
        """Return the block body as a BodyView."""
        node: BlockRule = self._node  # type: ignore[assignment]
        return BodyView(node.body)

    def to_dict(self, options: Optional[SerializationOptions] = None) -> Any:
        """Serialize, merging adjacent comments from the parent body."""
        result = super().to_dict(options=options)
        if (
            self._adjacent_comments
            and options is not None
            and options.with_comments
            and isinstance(result, dict)
        ):
            # Place adjacent comments at the outer level of the block dict,
            # alongside the label keys — not drilled into the body dict.
            existing = result.get(COMMENTS_KEY, [])
            result[COMMENTS_KEY] = self._adjacent_comments + existing
        return result

    def blocks(self, block_type: Optional[str] = None, *labels: str) -> List["BlockView"]:
        """Delegate to body."""
        node: BlockRule = self._node  # type: ignore[assignment]
        return BodyView(node.body).blocks(block_type, *labels)

    def attributes(self, name: Optional[str] = None) -> List["AttributeView"]:
        """Delegate to body."""
        node: BlockRule = self._node  # type: ignore[assignment]
        return BodyView(node.body).attributes(name)

    def attribute(self, name: str) -> Optional["AttributeView"]:
        """Delegate to body."""
        node: BlockRule = self._node  # type: ignore[assignment]
        return BodyView(node.body).attribute(name)


# See the note in `hcl2/query/body.py`: the two modules name each other in their
# annotations, and binding the name here rather than inside each method is what
# lets `typing.get_type_hints` resolve them.
from hcl2.query.body import BodyView  # noqa: E402  pylint: disable=wrong-import-position,cyclic-import
