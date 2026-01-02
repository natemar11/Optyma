"""Core types and base classes."""
from .types import OptymaResult, SolverStatus, ConflictReport, VariableInfo
from .base import AbstractAdapter
from .ir import (
    OptymaModel,
    Variable,
    Constraint,
    SOSConstraint,
    IndicatorConstraint,
    Objective,
    LinearExpression,
    LinearTerm,
    VarType,
    Sense,
    ConstraintSense,
    SOSType,
    SourceInfo,
)

__all__ = [
    "OptymaResult",
    "SolverStatus",
    "ConflictReport",
    "VariableInfo",
    "AbstractAdapter",
    "OptymaModel",
    "Variable",
    "Constraint",
    "SOSConstraint",
    "IndicatorConstraint",
    "Objective",
    "LinearExpression",
    "LinearTerm",
    "VarType",
    "Sense",
    "ConstraintSense",
    "SOSType",
    "SourceInfo",
]

