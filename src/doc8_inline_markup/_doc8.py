"""Expose the inline-markup check to doc8."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, override

from doc8.checks import ContentCheck

from doc8_inline_markup._rst import lint

if TYPE_CHECKING:
    from collections.abc import Iterator

    from doc8.parser import ParsedFile


_DIAGNOSTIC_CODE = "RST001"
_DIAGNOSTIC_MESSAGE = "Move inline code outside emphasis."


@dataclass(frozen=True, kw_only=True)
class _Diagnostic:
    line: int
    code: str
    message: str

    def __iter__(self) -> Iterator[int | str]:
        yield self.line
        yield self.code
        yield self.message


class CheckInlineMarkup(ContentCheck):
    """Report inline literals inside reStructuredText emphasis."""

    REPORTS = frozenset({_DIAGNOSTIC_CODE})

    @override
    def report_iter(
        self,
        parsed_file: ParsedFile,
    ) -> Iterator[_Diagnostic]:
        if parsed_file.extension.lower() == ".rst":
            for line in lint(
                text=parsed_file.contents,
                source=parsed_file.filename,
            ):
                yield _Diagnostic(
                    line=line,
                    code=_DIAGNOSTIC_CODE,
                    message=_DIAGNOSTIC_MESSAGE,
                )
