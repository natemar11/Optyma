# Optyma Adapters

Documentation for adapter implementations and feature support.

## Overview

Adapters translate solver-specific model formats into the universal Optyma IR. Each adapter implements the `AbstractAdapter` interface.

## AbstractAdapter Interface

All adapters must implement these methods:

```python
from optyma.core.base import AbstractAdapter

class AbstractAdapter(ABC):
    @abstractmethod
    def get_ir(self) -> OptymaModel:
        """Convert model to Optyma IR."""
        pass

    @abstractmethod
    def solve(self) -> OptymaResult:
        """Solve the model and return results."""
        pass

    @abstractmethod
    def get_constraints(self) -> Dict[str, Any]:
        """Return all constraints as {name: constraint_obj}."""
        pass

    @abstractmethod
    def relax_constraint(self, name: str) -> None:
        """Temporarily remove a constraint (for IIS debugging)."""
        pass

    @abstractmethod
    def restore_constraint(self, name: str) -> None:
        """Restore a previously relaxed constraint."""
        pass

    @abstractmethod
    def get_model_name(self) -> str:
        """Return the model name."""
        pass

    @abstractmethod
    def get_constraint_coeffs(self, name: str) -> Dict[str, float]:
        """Return coefficients {var_name: coeff} for a constraint."""
        pass

    @abstractmethod
    def get_variables(self) -> List[VariableInfo]:
        """Return list of variable information."""
        pass
```

## Feature Support Matrix

| Feature | PuLP | Pyomo | Gurobi | Notes |
|---------|------|-------|--------|-------|
| **Variables** |
| Continuous | ✓ | ✓ | ✓ | |
| Integer | ✓ | ✓ | ✓ | |
| Binary | ✓ | ✓ | ✓ | |
| Semi-continuous | - | - | ⚠ | Mapped to Continuous with warning |
| Semi-integer | - | - | ⚠ | Mapped to Integer with warning |
| Variable bounds | ✓ | ✓ | ✓ | |
| Initial value (MIP start) | ✓ | ✓ | ✓ | via varValue / value / Start |
| **Constraints** |
| Linear (LE/GE/EQ) | ✓ | ✓ | ✓ | |
| Range constraints | - | ✓ | - | `rhs_lower <= body <= rhs` |
| SOS1 | - | ✓ | ⚠ | Gurobi API has limited introspection |
| SOS2 | - | ✓ | ⚠ | Gurobi API has limited introspection |
| Indicator | - | - | ✓ | If-then constraints |
| **Objective** |
| Linear | ✓ | ✓ | ✓ | |
| Quadratic | - | - | ⚠ | Only linear terms extracted |
| Objective coefficients | ✓ | ✓ | ✓ | via `obj_coeffs` |
| **Other** |
| Source tracking | ✓ | ✓ | ✓ | via `_optyma_source` |
| Indexed variables | - | ✓ | - | group_name + indices |
| Indexed constraints | - | ✓ | - | group_name + indices |

Legend: ✓ = Supported, ⚠ = Partial/Warning, - = Not applicable/supported

---

## PuLP Adapter

### Usage

```python
import pulp as pl
from optyma.adapters.pulp_adapter import PulpAdapter

# Create PuLP model
model = pl.LpProblem("MyModel", pl.LpMaximize)
x = pl.LpVariable("x", lowBound=0)
y = pl.LpVariable("y", lowBound=0)
model += 3*x + 2*y  # Objective
model += x + y <= 10  # Constraint

# Convert to IR
adapter = PulpAdapter(model)
ir = adapter.get_ir()
```

### Features

**Variables:**
- All PuLP variable types supported (Continuous, Integer, Binary)
- Bounds extracted from `lowBound` and `upBound`
- Initial values from `varValue` (if set before solve)

**Constraints:**
- Linear constraints only
- Sense mapping: `-1` → LE, `0` → EQ, `1` → GE
- RHS computed from constraint constant

**Objective Coefficients:**
- Extracted from `model.objective` expression
- Available in `ir.obj_coeffs`

### Limitations

- No range constraints (PuLP doesn't support)
- No SOS constraints (PuLP doesn't support)
- Variables are flat (no indexed sets)

---

## Pyomo Adapter

### Usage

```python
import pyomo.environ as pyo
from optyma.adapters.pyomo_adapter import PyomoAdapter

# Create Pyomo model
model = pyo.ConcreteModel(name="MyModel")
model.x = pyo.Var([1, 2, 3], within=pyo.NonNegativeReals)
model.obj = pyo.Objective(expr=sum(model.x[i] for i in [1, 2, 3]))
model.con = pyo.Constraint(expr=model.x[1] + model.x[2] <= 10)

# Convert to IR
adapter = PyomoAdapter(model)
ir = adapter.get_ir()
```

### Features

**Variables:**
- Full support for indexed variables
- `group_name` = component name (e.g., "x")
- `indices` = index values (e.g., [1], [1, "A"])
- Initial values from `var.value`

**Constraints:**
- Linear constraints via `generate_standard_repn`
- Range constraints supported (`lb <= expr <= ub`)
- Nonlinear constraints skipped with warning

**SOS Constraints:**
- SOS1 and SOS2 fully supported
- Extracted from `pyo.SOSConstraint` components

**Objective Coefficients:**
- Extracted via standard representation
- Supports indexed objectives

### Limitations

- Nonlinear expressions not supported (logged, skipped)
- No indicator constraints in native Pyomo

### Special Handling

**Range Constraints:**
```python
# Pyomo range constraint
model.range_con = pyo.Constraint(expr=pyo.inequality(5, model.x, 15))

# Extracted as single IR constraint with sense=RANGE
# rhs_lower=5.0, rhs=15.0
```

---

## Gurobi Adapter

### Usage

```python
import gurobipy as gp
from gurobipy import GRB
from optyma.adapters.gurobi_adapter import GurobiAdapter

# Create Gurobi model
model = gp.Model("MyModel")
x = model.addVar(name="x", lb=0, obj=3.0)
y = model.addVar(name="y", lb=0, obj=2.0)
model.addConstr(x + y <= 10, "capacity")
model.update()

# Convert to IR
adapter = GurobiAdapter(model)
ir = adapter.get_ir()
```

### Features

**Variables:**
- All Gurobi variable types supported
- Semi-continuous/semi-integer mapped with warning
- MIP start values from `var.Start`
- Objective coefficients from `var.Obj`

**Constraints:**
- Linear constraints fully supported
- Row extraction via `model.getRow()`

**SOS Constraints:**
- Detected via `model.getSOSs()`
- Note: Gurobi API has limited introspection for SOS type

**Indicator Constraints:**
- Extracted via `model.getGenConstrs()`
- Full support for if-then constraints

**Objective:**
- Linear objectives fully supported
- Quadratic objectives: only linear terms extracted with warning

### Limitations

- Range constraints not natively supported
- SOS type detection limited by API
- Quadratic objectives partially supported

### Special Handling

**Semi-Continuous Variables:**
```python
# Gurobi semi-continuous variable
x = model.addVar(vtype=GRB.SEMICONT)

# Mapped to CONTINUOUS with warning:
# "Variable 'x' is semi-continuous. Mapping to CONTINUOUS."
```

**Indicator Constraints:**
```python
# Gurobi indicator constraint: if y=1, then x <= 10
model.addGenConstrIndicator(y, 1, x, GRB.LESS_EQUAL, 10)

# Extracted as IndicatorConstraint in IR
```

---

## Implementing a New Adapter

### Step 1: Create Adapter File

```python
# src/optyma/adapters/new_adapter.py
from ..core.base import AbstractAdapter
from ..core.types import OptymaResult, SolverStatus, VariableInfo
from ..core.ir import OptymaModel, Variable, Constraint, ...

class NewAdapter(AbstractAdapter):
    def __init__(self, model):
        self.model = model
        self._id_map = {}  # Map solver names to UUIDs
```

### Step 2: Implement get_ir()

```python
def get_ir(self) -> OptymaModel:
    ir_vars = self._extract_variables()
    ir_cons = self._extract_constraints(ir_vars)
    ir_obj = self._extract_objective(ir_vars)
    obj_coeffs = self._build_obj_coeffs(ir_vars, ir_obj)

    return OptymaModel(
        name=self.get_model_name(),
        variables=ir_vars,
        constraints=ir_cons,
        objective=ir_obj,
        obj_coeffs=obj_coeffs,
        stats={"solver_library": "new_solver"}
    )
```

### Step 3: Implement Supporting Methods

```python
def _extract_variables(self) -> Dict[str, Variable]:
    ir_vars = {}
    for v in self.model.get_variables():
        v_id = str(uuid.uuid4())
        self._id_map[v.name] = v_id
        ir_vars[v.name] = Variable(
            id=v_id,
            name=v.name,
            var_type=self._map_var_type(v),
            lb=v.lower_bound,
            ub=v.upper_bound,
            group_name=v.name,
            initial_value=getattr(v, 'initial_value', None)
        )
    return ir_vars
```

### Step 4: Add Tests

```python
# tests/test_new_adapter.py
def test_basic_conversion():
    model = create_new_solver_model()
    adapter = NewAdapter(model)
    ir = adapter.get_ir()

    assert len(ir.variables) == 2
    assert len(ir.constraints) == 1
```

---

## Best Practices

### ID Mapping

Always create a mapping from solver-specific identifiers to IR UUIDs:

```python
self._id_map: Dict[str, str] = {}

# When extracting variables
v_id = str(uuid.uuid4())
self._id_map[v.name] = v_id

# When building constraints (reference variables by their ID)
for var in constraint.variables():
    if var.name in self._id_map:
        terms.append(LinearTerm(
            var_id=self._id_map[var.name],
            coefficient=coeff
        ))
```

### Source Tracking

Check for and extract source information:

```python
source_info = getattr(obj, "_optyma_source", None)
ir_source = SourceInfo(**source_info) if source_info else None
```

### Warning on Unsupported Features

Emit warnings for features that can't be fully represented:

```python
import warnings

if is_quadratic(expr):
    warnings.warn(
        f"Quadratic expression detected. Only linear terms extracted."
    )
```

### Model State

Ensure model state is current before reading:

```python
def get_ir(self) -> OptymaModel:
    self.model.update()  # Gurobi-specific
    # ... extraction logic
```
