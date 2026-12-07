"""Lint inline code nested inside reStructuredText emphasis."""

from __future__ import annotations

from dataclasses import dataclass
from functools import partial
from types import MethodType
from typing import TYPE_CHECKING

from docutils import nodes
from docutils.frontend import get_default_settings
from docutils.parsers.rst import Parser
from docutils.parsers.rst.states import Inliner
from docutils.utils import escape2null, new_document

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from re import Match

type _InlineResult = tuple[
    str, list[nodes.Node], str, list[nodes.system_message]
]


@dataclass(frozen=True, kw_only=True)
class _InlineMatch:
    before: str
    inlines: list[nodes.Node]
    remaining: str
    messages: list[nodes.system_message]

    def __iter__(
        self,
    ) -> Iterator[str | list[nodes.Node] | list[nodes.system_message]]:
        yield self.before
        yield self.inlines
        yield self.remaining
        yield self.messages


class _LintInliner(Inliner):
    """Look for inline literals left as text by the emphasis handlers."""

    # Docutils interpolates these patterns from the concrete class namespace.
    simplename = Inliner.simplename
    emailc = Inliner.emailc
    non_whitespace_after = Inliner.non_whitespace_after
    non_whitespace_escape_before = Inliner.non_whitespace_escape_before
    uric = Inliner.uric
    uri_end = Inliner.uri_end
    non_unescaped_whitespace_escape_before = (
        Inliner.non_unescaped_whitespace_escape_before
    )

    def __init__(self) -> None:
        super().__init__()
        # Docutils dispatches to unbound handlers and unpacks their result.
        # types-docutils models these handlers as already bound.
        vars(self)["dispatch"] = {
            delimiter: partial(
                self._inspect_match,
                handler=MethodType(handler, self),
                inspect_markup=delimiter in {"*", "**"},
            )
            for delimiter, handler in self.dispatch.items()
        }
        self.lines: list[int] = []
        self._paragraph_lines: int | None = None

    @property
    def parent(self) -> nodes.Element:
        return self._parent

    @parent.setter
    def parent(self, value: nodes.Element, /) -> None:
        # The standard inliner sets parent at the start of every parse.
        self._parent = value
        self._paragraph_lines = None

    def _inspect_match(
        self,
        _inliner: Inliner,
        match: Match[str],
        lineno: int,
        /,
        *,
        handler: Callable[[Match[str], int], _InlineResult],
        inspect_markup: bool,
    ) -> _InlineMatch:
        remaining_lines = match.string.count("\n")
        if self._paragraph_lines is None:
            self._paragraph_lines = remaining_lines
        before, inlines, remaining, messages = handler(match, lineno)
        if (
            inspect_markup
            and inlines
            and isinstance(inlines[0], (nodes.strong, nodes.emphasis))
        ):
            raw = inlines[0].rawsource
            delimiter = match["start"]
            body = raw[len(delimiter) : -len(delimiter)]
            offset = self._literal_offset(text=body)
            if offset is not None:
                # Later handlers receive only the unconsumed suffix.
                span_offset = self._paragraph_lines - remaining_lines
                self.lines.append(
                    lineno + span_offset + before.count("\n") + offset
                )
        return _InlineMatch(
            before=before,
            inlines=inlines,
            remaining=remaining,
            messages=messages,
        )

    def _literal_offset(self, *, text: str) -> int | None:
        escaped = escape2null(text=text)
        for match in self.patterns.initial.finditer(escaped):
            if match["start"] != "\x60\x60" or self.quoted_start(match=match):
                continue
            end = self.patterns.literal.search(escaped[match.end("start") :])
            if end and end.start(1):
                return escaped.count("\n", 0, match.start("start"))
        return None


def lint(*, text: str, source: str) -> list[int]:
    """Return the line of the first nested inline literal per emphasis span."""
    inliner = _LintInliner()
    parser = Parser(inliner=inliner)
    settings = get_default_settings(Parser)
    settings.file_insertion_enabled = False
    settings.raw_enabled = False
    settings.report_level = 5
    settings.halt_level = 6
    settings.syntax_highlight = "none"
    document = new_document(source_path=source, settings=settings)
    parser.parse(inputstring=text, document=document)
    return sorted(inliner.lines)
