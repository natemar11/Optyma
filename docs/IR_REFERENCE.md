# Optyma IR Reference

Complete reference for the Optyma Internal Representation (IR) schema.

## Overview

The Optyma IR is a solver-agnostic format for representing optimization models. All models from supported libraries (PuLP, Pyomo, Gurobi) are converted to this format for analysis.

## Enums

### VarType

Variable domain types.

```python
class VarType(str, Enum):
    CONTINUOUS = "Continuous"
    INTEGER = "Integer"
    BINARY = "Binary"
```

### Sense

Objective function optimization direction.

```python
class Sense(str, Enum):
    MIN = "Minimize"
    MAX = "Maximize"
```

### ConstraintSense

Constraint comparison operators.

```python
class ConstraintSense(str, Enum):
    LE = "LE"     # <=
    GE = "GE"     # >=
    EQ = "EQ"     # =
    RANGE = "RANGE"  # lb <= expr <= ub
```

### SOSType

Special Ordered Set types.

```python
class SOSType(str, Enum):
    SOS1 = "SOS1"  # At most one variable can be non-zero
    SOS2 = "SOS2"  # At most two adjacent variables can be non-zero
```

## Models

### SourceInfo

Tracks the source code location where a model component was defined.

```python
class SourceInfo(BaseModel):
    file_path: str
    line_number: int
    fxn_name: Optional[str] = None
    code_snippet: Optional[str] = None
```

**Example:**
```python
SourceInfo(
    file_path="/path/to/model.py",
    line_number=42,
    fxn_name="build_model",
    code_snippet="x = model.addVar(name='x', lb=0)"
)
```

---

### Variable

Represents a decision variable in the optimization model.

```python
class Variable(BaseModel):
    id: str                                    # Internal UUID
    name: str                                  # Display name (e.g., "x[1,A]")
    var_type: VarType                          # Domain type
    lb: float = float("-inf")                  # Lower bound
    ub: float = float("inf")                   # Upper bound
    group_name: str                            # Container name (e.g., "x")
    indices: List[Union[str, int]] = []        # Index values (e.g., [1, "A"])
    initial_value: Optional[float] = None      # MIP start hint
    source: Optional[SourceInfo] = None        # Source location
```

**Example:**
```python
Variable(
    id="550e8400-e29b-41d4-a716-446655440000",
    name="x[1]",
    var_type=VarType.INTEGER,
    lb=0.0,
    ub=100.0,
    group_name="x",
    indices=[1],
    initial_value=50.0,
    source=SourceInfo(...)
)
```

**Notes:**
- `id` is a UUID generated at extraction time
- `name` may include indices for indexed variables
- `group_name` is the container name (useful for Pyomo indexed variables)
- `initial_value` is used for MIP warm-starting

---

### LinearTerm

A single term in a linear expression: coefficient * variable.

```python
class LinearTerm(BaseModel):
    var_id: str          # Reference to Variable.id
    coefficient: float   # Coefficient value
```

**Example:**
```python
LinearTerm(
    var_id="550e8400-e29b-41d4-a716-446655440000",
    coefficient=3.5
)
```

---

### LinearExpression

A linear expression: sum of (coefficient * variable) terms plus offset.

```python
class LinearExpression(BaseModel):
    terms: List[LinearTerm]   # List of terms
    offset: float = 0.0       # Constant offset
```

**Represents:** `offset + sum(coeff_i * var_i)`

**Example:**
```python
# Represents: 3.5*x + 2.0*y + 5.0
LinearExpression(
    terms=[
        LinearTerm(var_id="x_id", coefficient=3.5),
        LinearTerm(var_id="y_id", coefficient=2.0)
    ],
    offset=5.0
)
```

---

### Constraint

A linear constraint in the optimization model.

```python
class Constraint(BaseModel):
    id: str                                    # Internal UUID
    name: str                                  # Constraint name
    group_name: Optional[str] = None           # Container name
    indices: List[Union[str, int]] = []        # Index values
    body: LinearExpression                     # LHS expression
    sense: ConstraintSense                     # Comparison operator
    rhs: float                                 # Right-hand side
    rhs_lower: Optional[float] = None          # For RANGE: lower bound
    source: Optional[SourceInfo] = None        # Source location
```

**Standard form:** `body sense rhs`
**Range form:** `rhs_lower <= body <= rhs` (when sense=RANGE)

**Example - Standard:**
```python
# Represents: 2*x + 3*y <= 10
Constraint(
    id="uuid",
    name="capacity",
    body=LinearExpression(terms=[...], offset=0.0),
    sense=ConstraintSense.LE,
    rhs=10.0
)
```

**Example - Range:**
```python
# Represents: 5 <= 2*x + 3*y <= 15
Constraint(
    id="uuid",
    name="bounds",
    body=LinearExpression(terms=[...], offset=0.0),
    sense=ConstraintSense.RANGE,
    rhs=15.0,
    rhs_lower=5.0
)
```

---

### SOSConstraint

Special Ordered Set constraint.

```python
class SOSConstraint(BaseModel):
    id: str                              # Internal UUID
    name: str                            # Constraint name
    sos_type: SOSType                    # SOS1 or SOS2
    var_ids: List[str]                   # Variable IDs (ordered)
    weights: List[float]                 # Ordering weights
    source: Optional[SourceInfo] = None  # Source location
```

**SOS1:** At most one variable in the set can be non-zero.
**SOS2:** At most two adjacent (by weight order) variables can be non-zero.

**Example:**
```python
# SOS1: At most one of x1, x2, x3 can be non-zero
SOSConstraint(
    id="uuid",
    name="facility_choice",
    sos_type=SOSType.SOS1,
    var_ids=["x1_id", "x2_id", "x3_id"],
    weights=[1.0, 2.0, 3.0]
)
```

**Use Cases:**
- **SOS1:** Mutually exclusive choices, facility location
- **SOS2:** Piecewise linear approximations

---

### IndicatorConstraint

Indicator (implication) constraint.

```python
class IndicatorConstraint(BaseModel):
    id: str                              # Internal UUID
    name: str                            # Constraint name
    binary_var_id: str                   # ID of binary indicator variable
    active_value: int                    # Value (0 or 1) that activates
    implied_constraint: Constraint       # Constraint that must hold
    source: Optional[SourceInfo] = None  # Source location
```

**Semantics:** If binary_var == active_value, then implied_constraint must hold.

**Example:**
```python
# If y = 1, then 2*x1 + 3*x2 <= 10
IndicatorConstraint(
    id="uuid",
    name="conditional_capacity",
    binary_var_id="y_id",
    active_value=1,
    implied_constraint=Constraint(
        id="inner_uuid",
        name="capacity_if_active",
        body=LinearExpression(...),
        sense=ConstraintSense.LE,
        rhs=10.0
    )
)
```

**Advantages over Big-M:**
- No numerical issues from large M values
- Solver can exploit logical structure

---

### Objective

The objective function to optimize.

```python
class Objective(BaseModel):
    expression: LinearExpression   # Expression to optimize
    sense: Sense                   # MIN or MAX
```

**Example:**
```python
# Maximize: 5*x + 3*y + 100
Objective(
    expression=LinearExpression(
        terms=[
            LinearTerm(var_id="x_id", coefficient=5.0),
            LinearTerm(var_id="y_id", coefficient=3.0)
        ],
        offset=100.0
    ),
    sense=Sense.MAX
)
```

---

### OptymaModel

Complete optimization model in Optyma IR format.

```python
class OptymaModel(BaseModel):
    name: str
    variables: Dict[str, Variable]
    constraints: Dict[str, Constraint]
    sos_constraints: Dict[str, SOSConstraint] = {}
    indicator_constraints: Dict[str, IndicatorConstraint] = {}
    objective: Optional[Objective] = None
    obj_coeffs: Dict[str, float] = {}
    stats: Dict[str, Any] = {}
```

**Fields:**

| Field | Type | Description |
|-------|------|-------------|
| `name` | str | Model name |
| `variables` | Dict[str, Variable] | Variables keyed by name |
| `constraints` | Dict[str, Constraint] | Linear constraints keyed by name |
| `sos_constraints` | Dict[str, SOSConstraint] | SOS constraints keyed by name |
| `indicator_constraints` | Dict[str, IndicatorConstraint] | Indicator constraints keyed by name |
| `objective` | Optional[Objective] | Objective function (None for feasibility) |
| `obj_coeffs` | Dict[str, float] | Quick lookup: var_name → objective coefficient |
| `stats` | Dict[str, Any] | Solver-specific metadata |

**Example:**
```python
OptymaModel(
    name="ProductionPlan",
    variables={"x": Variable(...), "y": Variable(...)},
    constraints={"capacity": Constraint(...), "demand": Constraint(...)},
    sos_constraints={},
    indicator_constraints={},
    objective=Objective(...),
    obj_coeffs={"x": 5.0, "y": 3.0},
    stats={"solver_library": "pulp", "num_vars": 2, "num_constrs": 2}
)
```

## JSON Serialization

All IR models can be serialized to JSON using Pydantic's `model_dump()`:

```python
ir = adapter.get_ir()
json_data = ir.model_dump()

# Or as JSON string
import json
json_str = json.dumps(ir.model_dump(), indent=2, default=str)
```

## Type Aliases

For convenience in type hints:

```python
from optyma.core.ir import (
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
    SourceInfo
)
```
