"""
Test script for PuLP model -> IR conversion.
Creates a simple linear programming problem and converts it to Optyma IR.
"""
import pulp as pl
from optyma.adapters.pulp_adapter import PulpAdapter

# Create a simple LP problem
# Maximize: 3*x + 2*y
# Subject to:
#   x + y <= 10
#   2*x + y <= 15
#   x >= 0, y >= 0

model = pl.LpProblem("TestProblem", pl.LpMaximize)

# Variables
x = pl.LpVariable("x", lowBound=0, cat=pl.LpContinuous)
y = pl.LpVariable("y", lowBound=0, cat=pl.LpContinuous)

# Objective
model += 3*x + 2*y, "Objective"

# Constraints
model += x + y <= 10, "Constraint1"
model += 2*x + y <= 15, "Constraint2"

# Convert to IR
adapter = PulpAdapter(model)
ir = adapter.get_ir()

# Print IR summary
print("=" * 60)
print("PuLP Model -> IR Conversion")
print("=" * 60)
print(f"\nModel Name: {ir.name}")
print(f"\nVariables ({len(ir.variables)}):")
for var_name, var in ir.variables.items():
    print(f"  - {var_name}: type={var.var_type.value}, bounds=[{var.lb}, {var.ub}]")

print(f"\nConstraints ({len(ir.constraints)}):")
for con_name, con in ir.constraints.items():
    # Build constraint string representation
    terms_str = " + ".join([f"{term.coefficient}*v{term.variable_id[:8]}" 
                            for term in con.body.terms])
    if con.body.offset != 0:
        terms_str += f" + {con.body.offset}"
    print(f"  - {con_name}: {terms_str} {con.sense.value} {con.rhs}")

if ir.objective:
    obj_terms = " + ".join([f"{term.coefficient}*v{term.variable_id[:8]}" 
                           for term in ir.objective.expression.terms])
    if ir.objective.expression.offset != 0:
        obj_terms += f" + {ir.objective.expression.offset}"
    print(f"\nObjective: {ir.objective.sense.value} {obj_terms}")

# Export IR as JSON for comparison
import json
ir_dict = ir.model_dump()
print("\n" + "=" * 60)
print("IR as JSON (for comparison):")
print("=" * 60)
print(json.dumps(ir_dict, indent=2, default=str))

