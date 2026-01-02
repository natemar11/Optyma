# Optyma Quickstart Guide

Get started with Optyma in minutes.

## Installation

```bash
# Basic installation (PuLP only)
pip install optyma

# With Pyomo support
pip install optyma[pyomo]

# With Gurobi support (requires Gurobi license)
pip install optyma[gurobi]

# Development installation
pip install -e ".[dev]"
```

## Basic Usage

### Converting a PuLP Model to IR

```python
import pulp as pl
from optyma.adapters.pulp_adapter import PulpAdapter

# Create a simple PuLP model
model = pl.LpProblem("Production", pl.LpMaximize)

# Variables
x = pl.LpVariable("chairs", lowBound=0, cat=pl.LpInteger)
y = pl.LpVariable("tables", lowBound=0, cat=pl.LpInteger)

# Objective: Maximize profit
model += 45*x + 80*y, "Profit"

# Constraints
model += 5*x + 20*y <= 400, "Wood"
model += 10*x + 15*y <= 450, "Labor"

# Convert to Optyma IR
adapter = PulpAdapter(model)
ir = adapter.get_ir()

# Explore the IR
print(f"Model: {ir.name}")
print(f"Variables: {list(ir.variables.keys())}")
print(f"Constraints: {list(ir.constraints.keys())}")
print(f"Objective coefficients: {ir.obj_coeffs}")
```

**Output:**
```
Model: Production
Variables: ['chairs', 'tables']
Constraints: ['Wood', 'Labor']
Objective coefficients: {'chairs': 45.0, 'tables': 80.0}
```

### Converting a Pyomo Model

```python
import pyomo.environ as pyo
from optyma.adapters.pyomo_adapter import PyomoAdapter

# Create a Pyomo model
model = pyo.ConcreteModel(name="Transportation")

# Sets
model.origins = pyo.Set(initialize=['A', 'B'])
model.destinations = pyo.Set(initialize=[1, 2, 3])

# Variables (indexed)
model.x = pyo.Var(model.origins, model.destinations, within=pyo.NonNegativeReals)

# Objective
model.cost = pyo.Objective(
    expr=sum(model.x[i,j] * (ord(i) + j) for i in model.origins for j in model.destinations),
    sense=pyo.minimize
)

# Constraints
model.supply = pyo.Constraint(model.origins, rule=lambda m, i: sum(m.x[i,j] for j in m.destinations) <= 100)

# Convert to IR
adapter = PyomoAdapter(model)
ir = adapter.get_ir()

# See indexed variables
for name, var in ir.variables.items():
    print(f"{name}: group={var.group_name}, indices={var.indices}")
```

**Output:**
```
x[A,1]: group=x, indices=['A', 1]
x[A,2]: group=x, indices=['A', 2]
x[A,3]: group=x, indices=['A', 3]
x[B,1]: group=x, indices=['B', 1]
x[B,2]: group=x, indices=['B', 2]
x[B,3]: group=x, indices=['B', 3]
```

### Converting a Gurobi Model

```python
import gurobipy as gp
from gurobipy import GRB
from optyma.adapters.gurobi_adapter import GurobiAdapter

# Create a Gurobi model
model = gp.Model("Portfolio")

# Variables with objective coefficients
stocks = ['AAPL', 'GOOGL', 'MSFT']
x = model.addVars(stocks, lb=0, ub=1, obj=[0.12, 0.10, 0.08], name="alloc")

# Constraint
model.addConstr(x.sum() == 1, "budget")

# Set MIP start values
for s in stocks:
    x[s].Start = 1/3

model.update()

# Convert to IR
adapter = GurobiAdapter(model)
ir = adapter.get_ir()

# Check objective coefficients
print(f"Objective coefficients: {ir.obj_coeffs}")

# Check initial values
for name, var in ir.variables.items():
    if var.initial_value:
        print(f"{name}: initial_value={var.initial_value}")
```

## Working with Constraints

### Inspecting Constraint Details

```python
# Get a specific constraint
con = ir.constraints["Wood"]

print(f"Constraint: {con.name}")
print(f"Sense: {con.sense}")
print(f"RHS: {con.rhs}")

# Print the expression
for term in con.body.terms:
    # Look up variable name from ID
    var_name = next(name for name, v in ir.variables.items() if v.id == term.var_id)
    print(f"  {term.coefficient} * {var_name}")
```

### Range Constraints (Pyomo)

```python
import pyomo.environ as pyo
from optyma.adapters.pyomo_adapter import PyomoAdapter

model = pyo.ConcreteModel()
model.x = pyo.Var(within=pyo.NonNegativeReals)

# Range constraint: 5 <= x <= 15
model.bounds = pyo.Constraint(expr=pyo.inequality(5, model.x, 15))

adapter = PyomoAdapter(model)
ir = adapter.get_ir()

con = ir.constraints["bounds"]
print(f"Sense: {con.sense}")  # RANGE
print(f"Lower: {con.rhs_lower}")  # 5.0
print(f"Upper: {con.rhs}")  # 15.0
```

## Special Constraint Types

### SOS Constraints (Pyomo)

```python
import pyomo.environ as pyo
from optyma.adapters.pyomo_adapter import PyomoAdapter

model = pyo.ConcreteModel()
model.locations = pyo.Set(initialize=[1, 2, 3])
model.y = pyo.Var(model.locations, within=pyo.Binary)

# SOS1: At most one location can be selected
model.sos = pyo.SOSConstraint(var=model.y, sos=1)

adapter = PyomoAdapter(model)
ir = adapter.get_ir()

# Access SOS constraints
for name, sos in ir.sos_constraints.items():
    print(f"{name}: type={sos.sos_type}, vars={len(sos.var_ids)}")
```

### Indicator Constraints (Gurobi)

```python
import gurobipy as gp
from gurobipy import GRB
from optyma.adapters.gurobi_adapter import GurobiAdapter

model = gp.Model()
x = model.addVar(name="production", lb=0)
y = model.addVar(name="active", vtype=GRB.BINARY)

# If active=1, then production >= 100
model.addGenConstrIndicator(y, 1, x >= 100, name="min_production")

model.update()

adapter = GurobiAdapter(model)
ir = adapter.get_ir()

# Access indicator constraints
for name, ind in ir.indicator_constraints.items():
    print(f"{name}:")
    print(f"  If {ind.binary_var_id} = {ind.active_value}")
    print(f"  Then: {ind.implied_constraint.sense} {ind.implied_constraint.rhs}")
```

## Exporting to JSON

```python
import json

# Get IR
adapter = PulpAdapter(model)
ir = adapter.get_ir()

# Export to dictionary
data = ir.model_dump()

# Save to file
with open("model_ir.json", "w") as f:
    json.dump(data, f, indent=2, default=str)

# Pretty print
print(json.dumps(data, indent=2, default=str))
```

## Solving Models

```python
from optyma.adapters.pulp_adapter import PulpAdapter
from optyma.core.types import SolverStatus

adapter = PulpAdapter(model)
result = adapter.solve()

if result.status == SolverStatus.OPTIMAL:
    print(f"Optimal value: {result.obj_value}")
    print(f"Solve time: {result.solve_time:.3f}s")
elif result.status == SolverStatus.INFEASIBLE:
    print("Model is infeasible!")
```

## CLI Usage

```bash
# Check a model file
optyma check my_model.py

# Debug an infeasible model
optyma debug my_model.py

# Get help
optyma --help
```

## Next Steps

- See [IR_REFERENCE.md](IR_REFERENCE.md) for complete IR schema documentation
- See [ADAPTERS.md](ADAPTERS.md) for adapter-specific features
- See [ARCHITECTURE.md](ARCHITECTURE.md) for system design details
