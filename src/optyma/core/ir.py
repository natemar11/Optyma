"""
Optyma Internal Representation (IR) Schema

This module defines the core data structures for representing optimization models
in a solver-agnostic format. The IR serves as the universal intermediate format
that all adapters translate to/from.
"""
from enum import Enum
from typing import List, Optional, Union, Dict, Any
from pydantic import BaseModel, Field


# =============================================================================
# Enums
# =============================================================================

class VarType(str, Enum):
    """Variable domain types."""
    CONTINUOUS = "Continuous"
    INTEGER = "Integer"
    BINARY = "Binary"


class Sense(str, Enum):
    """Objective function optimization direction."""
    MIN = "Minimize"
    MAX = "Maximize"


class ConstraintSense(str, Enum):
    """Constraint comparison operators."""
    LE = "LE"  # <=
    GE = "GE"  # >=
    EQ = "EQ"  # =
    RANGE = "RANGE"  # lb <= expr <= ub


class SOSType(str, Enum):
    """Special Ordered Set types."""
    SOS1 = "SOS1"  # At most one variable can be non-zero
    SOS2 = "SOS2"  # At most two adjacent variables can be non-zero


# =============================================================================
# Source Tracking
# =============================================================================

class SourceInfo(BaseModel):
    """Tracks the source code location where a model component was defined."""
    file_path: str
    line_number: int
    fxn_name: Optional[str] = None
    code_snippet: Optional[str] = None


# =============================================================================
# Variables
# =============================================================================

class Variable(BaseModel):
    """
    Represents a decision variable in the optimization model.

    Attributes:
        id: Internal UUID for cross-referencing
        name: Display name (may include indices like "x[1,A]")
        var_type: Domain type (continuous, integer, binary)
        lb: Lower bound (default: -inf)
        ub: Upper bound (default: +inf)
        group_name: Container/set name for indexed variables (e.g., "x" for x[1])
        indices: Index values for indexed variables (e.g., [1, "A"])
        initial_value: MIP start hint value (optional)
        source: Source code location where defined
    """
    id: str
    name: str
    var_type: VarType
    lb: float = Field(default=float("-inf"))
    ub: float = Field(default=float("inf"))

    # For indexed variables (Pyomo, etc.)
    group_name: str
    indices: List[Union[str, int]] = Field(default_factory=list)

    # MIP start hint
    initial_value: Optional[float] = None

    source: Optional[SourceInfo] = None


# =============================================================================
# Expressions
# =============================================================================

class LinearTerm(BaseModel):
    """A single term in a linear expression: coefficient * variable."""
    var_id: str
    coefficient: float


class LinearExpression(BaseModel):
    """
    A linear expression: sum of (coefficient * variable) terms plus offset.

    Represents: offset + sum(coeff_i * var_i)
    """
    terms: List[LinearTerm]
    offset: float = 0.0


# =============================================================================
# Constraints
# =============================================================================

class Constraint(BaseModel):
    """
    A linear constraint in the optimization model.

    Standard form: body sense rhs
    Range form: rhs_lower <= body <= rhs (when sense=RANGE)

    Attributes:
        id: Internal UUID
        name: Constraint name
        group_name: Container name for indexed constraints
        indices: Index values for indexed constraints
        body: Left-hand side linear expression
        sense: Comparison operator (LE, GE, EQ, RANGE)
        rhs: Right-hand side value (upper bound for RANGE)
        rhs_lower: Lower bound for RANGE constraints
        source: Source code location
    """
    id: str
    name: str
    group_name: Optional[str] = None
    indices: List[Union[str, int]] = Field(default_factory=list)
    body: LinearExpression
    sense: ConstraintSense
    rhs: float
    rhs_lower: Optional[float] = None  # For RANGE constraints
    source: Optional[SourceInfo] = None


class SOSConstraint(BaseModel):
    """
    Special Ordered Set constraint.

    SOS1: At most one variable in the set can be non-zero.
    SOS2: At most two adjacent (by weight order) variables can be non-zero.

    Common uses:
    - SOS1: Mutually exclusive choices, facility location
    - SOS2: Piecewise linear approximations

    Attributes:
        id: Internal UUID
        name: Constraint name
        sos_type: SOS1 or SOS2
        var_ids: Variable IDs in the set (ordered by weights)
        weights: Ordering weights for the variables
        source: Source code location
    """
    id: str
    name: str
    sos_type: SOSType
    var_ids: List[str]
    weights: List[float]
    source: Optional[SourceInfo] = None


class IndicatorConstraint(BaseModel):
    """
    Indicator (implication) constraint.

    Semantics: If binary_var == active_value, then the linear constraint must hold.

    Example: If y = 1, then 2*x1 + 3*x2 <= 10

    This is an alternative to big-M formulations that avoids numerical issues.

    Attributes:
        id: Internal UUID
        name: Constraint name
        binary_var_id: ID of the binary indicator variable
        active_value: Value (0 or 1) that activates the constraint
        implied_constraint: The linear constraint that must hold when active
        source: Source code location
    """
    id: str
    name: str
    binary_var_id: str
    active_value: int  # 0 or 1
    implied_constraint: Constraint
    source: Optional[SourceInfo] = None


# =============================================================================
# Objective
# =============================================================================

class Objective(BaseModel):
    """
    The objective function to optimize.

    Attributes:
        expression: Linear expression to minimize or maximize
        sense: Optimization direction (MIN or MAX)
    """
    expression: LinearExpression
    sense: Sense


# =============================================================================
# Complete Model
# =============================================================================

class OptymaModel(BaseModel):
    """
    Complete optimization model in Optyma IR format.

    This is the top-level container that holds all model components.
    Adapters translate solver-specific models to/from this format.

    Attributes:
        name: Model name
        variables: Decision variables (keyed by name)
        constraints: Linear constraints (keyed by name)
        sos_constraints: SOS1/SOS2 constraints (keyed by name)
        indicator_constraints: Indicator constraints (keyed by name)
        objective: Objective function (optional for feasibility problems)
        obj_coeffs: Quick lookup of variable -> objective coefficient
        stats: Solver-specific metadata and statistics
    """
    name: str
    variables: Dict[str, Variable]
    constraints: Dict[str, Constraint]
    sos_constraints: Dict[str, SOSConstraint] = Field(default_factory=dict)
    indicator_constraints: Dict[str, IndicatorConstraint] = Field(default_factory=dict)
    objective: Optional[Objective] = None
    obj_coeffs: Dict[str, float] = Field(default_factory=dict)
    stats: Dict[str, Any] = Field(default_factory=dict)
