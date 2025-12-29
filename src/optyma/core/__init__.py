"""Core types and base classes."""
from .types import OptymaResult, SolverStatus, ConflictReport, VariableInfo
from .base import AbstractAdapter

__all__ = ["OptymaResult", "SolverStatus", "ConflictReport", "VariableInfo", "AbstractAdapter"]

