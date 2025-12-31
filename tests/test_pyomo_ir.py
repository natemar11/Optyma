"""
Test script for Pyomo model -> IR conversion.
Creates the same linear programming problem as test_pulp_ir.py and converts it to Optyma IR.
"""
import pyomo.environ as pyo
from optyma.adapters.pyomo_adapter import PyomoAdapter

# Create the same LP problem as in test_pulp_ir.py
# Maximize: 3*x + 2*y
# Subject to:
#   x + y <= 10
#   2*x + y <= 15
#   x >= 0, y >= 0

model = pyo.ConcreteModel(name="TestProblem")

# Variables
model.x = pyo.Var(domain=pyo.NonNegativeReals)
model.y = pyo.Var(domain=pyo.NonNegativeReals)

# Objective
model.objective = pyo.Objective(expr=3*model.x + 2*model.y, sense=pyo.maximize)

# Constraints
model.constraint1 = pyo.Constraint(expr=model.x + model.y <= 10)
model.constraint2 = pyo.Constraint(expr=2*model.x + model.y <= 15)

# Convert to IR
adapter = PyomoAdapter(model)
ir = adapter.get_ir()

# Print IR summary
print("=" * 60)
print("Pyomo Model -> IR Conversion")
print("=" * 60)
print(f"\nModel Name: {ir.name}")
print(f"\nVariables ({len(ir.variables)}):")
for var_name, var in ir.variables.items():
    print(f"  - {var_name}: type={var.var_type.value}, bounds=[{var.lb}, {var.ub}], "
          f"group={var.group_name}, indices={var.indices}")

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

