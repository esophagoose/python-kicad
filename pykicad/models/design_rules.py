"""Models for KiCad custom design rule (``.kicad_dru``) files."""

from __future__ import annotations

from typing import List, Optional, Union

from pydantic import BaseModel, ConfigDict, Field


class DesignRulesModel(BaseModel):
    """Base for design rule models.

    A clause this library does not model is kept as an extra field named after
    its keyword. The field holds one list of raw S-expression arguments per
    occurrence, so unknown clauses are written back exactly as they were read.
    """

    model_config = ConfigDict(extra="allow")


class Constraint(DesignRulesModel):
    """A ``(constraint <type> ...)`` clause.

    ``arguments`` holds the values that follow the type: the disallowed item
    types of ``disallow``, the expression of ``assertion``, or the connection
    style of ``zone_connection``. Limits are DRC expressions such as
    ``"0.2mm"`` or ``"5mil"`` and keep the spelling of the source.
    """

    type: str
    arguments: List[str] = Field(default_factory=list)
    min: Optional[str] = None
    opt: Optional[str] = None
    max: Optional[str] = None
    within_diff_pairs: bool = False


class Rule(DesignRulesModel):
    """A named ``(rule ...)`` with its layer, condition, and constraints."""

    name: str
    layer: Optional[str] = None
    condition: Optional[str] = None
    constraints: List[Constraint] = Field(default_factory=list)
    severity: Optional[str] = None


class DesignRules(DesignRulesModel):
    """A custom design rules document.

    ``version`` is ``None`` when the source has no ``(version ...)`` clause,
    which KiCad only accepts for a file without rules.
    """

    version: Optional[Union[int, float]] = 1
    rules: List[Rule] = Field(default_factory=list)
