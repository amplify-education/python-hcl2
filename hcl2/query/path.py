"""Structural path parser for the hq query language."""

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple


class QuerySyntaxError(Exception):
    """Raised when a structural path cannot be parsed."""


@dataclass(frozen=True)
class PathSegment:
    """A single segment in a structural path."""

    name: str  # identifier or "*" for wildcard
    select_all: bool  # True if [*] suffix
    index: Optional[int]  # integer if [N] suffix, None otherwise
    recursive: bool = False  # True for ".." recursive descent
    predicate: object = None  # PredicateNode if [select(...)] suffix
    type_filter: Optional[str] = None  # e.g. "function_call" in function_call:name
    skip_labels: bool = False  # True if ~ suffix (skip remaining block labels)


# Optional type qualifier prefix:  type_filter:name~?[bracket]?
_SEGMENT_RE = re.compile(r"^(?:([a-z_]+):)?([a-zA-Z_][a-zA-Z0-9_-]*|\*)(~)?(?:\[(\*|[0-9]+)\])?\??$")


def parse_path(path_str: str) -> List[PathSegment]:  # pylint: disable=too-many-locals
    """Parse a structural path string into segments.

    Grammar:
        path    := segment ("." segment)*
        segment := name ("[*]" | "[" INT "]")?
        name    := "*" | IDENTIFIER

    Raises QuerySyntaxError on invalid input.
    """
    if not path_str or not path_str.strip():
        raise QuerySyntaxError("Empty path")

    # jq compat: .[] is an alias for [*]
    path_str = _normalize_jq_iterate(path_str)

    segments: List[PathSegment] = []
    parts = _split_path(path_str)

    for is_recursive, part in parts:
        # Check for [select(...)] syntax
        select_match = _extract_select(part)
        if select_match is not None:
            seg_name, predicate, type_filter, skip, sel_all, sel_idx = select_match
            segments.append(
                PathSegment(
                    name=seg_name,
                    select_all=sel_all,
                    index=sel_idx,
                    recursive=is_recursive,
                    predicate=predicate,
                    type_filter=type_filter,
                    skip_labels=skip,
                )
            )
            continue

        match = _SEGMENT_RE.match(part)
        if not match:
            raise QuerySyntaxError(f"Invalid path segment: {part!r} in {path_str!r}")

        type_filter = match.group(1)  # optional "type:" prefix
        name = match.group(2)
        skip_labels = match.group(3) is not None  # "~" suffix
        bracket = match.group(4)

        if bracket is None:
            segments.append(
                PathSegment(
                    name=name,
                    select_all=False,
                    index=None,
                    recursive=is_recursive,
                    type_filter=type_filter,
                    skip_labels=skip_labels,
                )
            )
        elif bracket == "*":
            segments.append(
                PathSegment(
                    name=name,
                    select_all=True,
                    index=None,
                    recursive=is_recursive,
                    type_filter=type_filter,
                    skip_labels=skip_labels,
                )
            )
        else:
            segments.append(
                PathSegment(
                    name=name,
                    select_all=False,
                    index=int(bracket),
                    recursive=is_recursive,
                    type_filter=type_filter,
                    skip_labels=skip_labels,
                )
            )

    return segments


def _skip_quoted_string(text: str, start: int) -> int:
    """Return the index immediately after the double-quoted string at *start*."""
    i = start + 1
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text):
            i += 2
            continue
        if text[i] == '"':
            return i + 1
        i += 1
    return len(text)


def _normalize_jq_iterate(path_str: str) -> str:
    """Replace jq-style ``.[]`` with ``[*]`` outside quoted strings."""
    if '"' not in path_str:
        return path_str.replace(".[]", "[*]")
    out: List[str] = []
    i = 0
    while i < len(path_str):
        if path_str[i] == '"':
            end = _skip_quoted_string(path_str, i)
            out.append(path_str[i:end])
            i = end
        elif path_str.startswith(".[]", i):
            out.append("[*]")
            i += 3
        else:
            out.append(path_str[i])
            i += 1
    return "".join(out)


def _find_matching_paren(text: str, start: int) -> int:
    """Return the index of the ')' closing an open '(' before *start*, or -1."""
    paren_depth = 1
    i = start
    while i < len(text):
        char = text[i]
        if char == '"':
            i = _skip_quoted_string(text, i)
            continue
        if char == "(":
            paren_depth += 1
        elif char == ")":
            paren_depth -= 1
            if paren_depth == 0:
                return i
        i += 1
    return -1


def _split_path(path_str: str) -> List[Tuple[bool, str]]:
    """Split a path string into (is_recursive, segment_text) pairs.

    Handles both single dots (normal) and double dots (recursive descent).
    Bracket-, paren-, and quote-aware: dots inside ``[...]``, ``(...)``,
    or ``"..."`` are not treated as separators.
    """
    result: List[Tuple[bool, str]] = []
    i = 0
    current: List[str] = []
    bracket_depth = 0
    paren_depth = 0
    pending_recursive = False

    while i < len(path_str):
        char = path_str[i]

        if char == "[":
            bracket_depth += 1
            current.append(char)
            i += 1
        elif char == "]":
            bracket_depth -= 1
            current.append(char)
            i += 1
        elif char == "(":
            paren_depth += 1
            current.append(char)
            i += 1
        elif char == ")":
            paren_depth -= 1
            current.append(char)
            i += 1
        elif char == '"':
            end = _skip_quoted_string(path_str, i)
            current.append(path_str[i:end])
            i = end
        elif char == "." and current and path_str[i + 1 : i + 2] == "[" and not bracket_depth + paren_depth:
            # jq-style ".[...]": the dot only introduces the bracket, so it is not a separator
            i += 1
        elif char == "." and bracket_depth == 0 and paren_depth == 0:
            if current:
                result.append((pending_recursive, "".join(current)))
                current = []
                pending_recursive = False
            elif pending_recursive:
                raise QuerySyntaxError(f"Expected segment after '..': {path_str!r}")
            elif not result:
                raise QuerySyntaxError(f"Path cannot start with '.': {path_str!r}")

            if i + 1 < len(path_str) and path_str[i + 1] == ".":
                i += 2  # skip both dots
                pending_recursive = True
                if i >= len(path_str) or path_str[i] == ".":
                    raise QuerySyntaxError(f"Expected segment after '..': {path_str!r}")
            else:
                i += 1  # skip single dot
        else:
            current.append(char)
            i += 1

    if current:
        result.append((pending_recursive, "".join(current)))
    elif pending_recursive:
        raise QuerySyntaxError(f"Expected segment after '..': {path_str!r}")

    if not result:
        raise QuerySyntaxError(f"Empty path: {path_str!r}")

    return result


def _extract_select(part: str) -> Optional[tuple]:  # pylint: disable=too-many-locals
    """Extract ``name[select(...)]`` from a segment string.

    Returns ``(name, predicate_node)`` or ``None`` if not a select bracket.
    """
    select_marker = "[select("
    idx = part.find(select_marker)
    if idx == -1:
        return None

    seg_name = part[:idx]
    if not seg_name or not re.match(r"^(?:[a-z_]+:)?(?:[a-zA-Z_][a-zA-Z0-9_-]*|\*)~?$", seg_name):
        raise QuerySyntaxError(f"Invalid segment name before [select(): {seg_name!r}")

    # Parse optional type_filter:name prefix
    type_filter = None
    if ":" in seg_name:
        type_filter, seg_name = seg_name.split(":", 1)

    # Parse optional ~ suffix
    skip_labels = seg_name.endswith("~")
    if skip_labels:
        seg_name = seg_name[:-1]

    # Find matching )] for select(...), allowing optional trailing [*] or [N]
    inner_start = idx + len(select_marker)
    close_paren = _find_matching_paren(part, inner_start)
    if close_paren == -1 or close_paren + 1 >= len(part) or part[close_paren + 1] != "]":
        raise QuerySyntaxError(f"Expected )] at end of select bracket in: {part!r}")
    inner = part[inner_start:close_paren]
    tail = part[close_paren + 2 :]  # text after ")]"

    from hcl2.query.predicate import parse_predicate

    predicate = parse_predicate(inner)

    # Parse optional trailing [*] or [N] after [select(...)], with optional ?
    select_all = True  # default: select returns all matches
    index = None
    if tail:
        # Strip trailing ? (optional operator is a no-op at segment level)
        clean_tail = tail.rstrip("?")
        if clean_tail:
            tail_match = re.match(r"^\[(\*|[0-9]+)\]$", clean_tail)
            if not tail_match:
                raise QuerySyntaxError(f"Unexpected suffix after [select(...)]: {tail!r} in {part!r}")
            bracket = tail_match.group(1)
            if bracket == "*":
                select_all = True
            else:
                select_all = False
                index = int(bracket)

    return (seg_name, predicate, type_filter, skip_labels, select_all, index)
