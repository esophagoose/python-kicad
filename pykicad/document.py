"""Document provenance kept separate from KiCad data models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

from pydantic import BaseModel

from pykicad.parser.sexp import sexp_fingerprint


ModelT = TypeVar("ModelT", bound=BaseModel)


@dataclass
class KicadDocument(Generic[ModelT]):
    """A parsed model together with its original source and parse-time state."""

    model: ModelT
    source: str
    _snapshot: Any = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._snapshot = sexp_fingerprint(
            self.model.model_dump(mode="python", by_alias=True)
        )

    @property
    def is_modified(self) -> bool:
        return (
            sexp_fingerprint(self.model.model_dump(mode="python", by_alias=True))
            != self._snapshot
        )
