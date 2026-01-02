"""
Test script for Pyomo model -> IR conversion.
Creates a linear programming problem and converts it to Optyma IR.
Includes tests for new IR features: obj_coeffs, initial_value, range constraints, SOS.
"""
import pyomo.environ as pyo
from optyma.adapters.pyomo_adapter import PyomoAdapter

# Create a more comprehensive model to test all features
# Maximize: 3*x + 2*y
# Subject to:
#   x + y <= 10
#   2*x + y <= 15
#   5 <= x + 2*y <= 20  (range constraint)
#   x >= 0, y >= 0

model = pyo.ConcreteModel(name="TestProblem")

# Scalar Variables
model.x = pyo.Var(domain=pyo.NonNegativeReals)
model.y = pyo.Var(domain=pyo.NonNegativeReals)

# Indexed Variables (to test group_name/indices)
model.locations = pyo.Set(initialize=[1, 2, 3])
model.z = pyo.Var(model.locations, domain=pyo.NonNegativeReals, bounds=(0, 100))

# Set initial values (MIP start hints)
model.x.value = 5.0
model.y.value = 3.0
model.z[1].value = 10.0
model.z[2].value = 20.0
model.z[3].value = 30.0

# Objective
model.objective = pyo.Objective(
    expr=3*model.x + 2*model.y + sum(model.z[i] for i in model.locations),
    sense=pyo.maximize
)

# Standard Constraints
model.constraint1 = pyo.Constraint(expr=model.x + model.y <= 10)
model.constraint2 = pyo.Constraint(expr=2*model.x + model.y <= 15)

# Range Constraint: 5 <= x + 2*y <= 20
model.range_con = pyo.Constraint(expr=pyo.inequality(5, model.x + 2*model.y, 20))

# SOS1 Constraint: At most one z[i] can be non-zero
model.sos1_con = pyo.SOSConstraint(var=model.z, sos=1)

# Convert to IR
adapter = PyomoAdapter(model)
ir = adapter.get_ir()

# Print IR summary
print("=" * 60)
print("Pyomo Model -> IR Conversion")
print("=" * 60)
print(f"\nModel Name: {ir.name}")

# Variables with new fields
print(f"\nVariables ({len(ir.variables)}):")
for var_name, var in ir.variables.items():
    init_str = f", initial={var.initial_value}" if var.initial_value is not None else ""
    print(f"  - {var_name}: type={var.var_type.value}, bounds=[{var.lb}, {var.ub}], "
          f"group={var.group_name}, indices={var.indices}{init_str}")

# Constraints with range support
print(f"\nConstraints ({len(ir.constraints)}):")
for con_name, con in ir.constraints.items():
    terms_str = " + ".join([f"{term.coefficient}*v{term.var_id[:8]}"
                            for term in con.body.terms])
    if con.body.offset != 0:
        terms_str += f" + {con.body.offset}"

    if con.sense.value == "RANGE":
        print(f"  - {con_name}: {con.rhs_lower} <= {terms_str} <= {con.rhs}")
    else:
        print(f"  - {con_name}: {terms_str} {con.sense.value} {con.rhs}")

# SOS Constraints
print(f"\nSOS Constraints ({len(ir.sos_constraints)}):")
for name, sos in ir.sos_constraints.items():
    print(f"  - {name}: type={sos.sos_type.value}, vars={len(sos.var_ids)}, weights={sos.weights}")

# Indicator Constraints (should be empty for Pyomo basic usage)
print(f"\nIndicator Constraints: {len(ir.indicator_constraints)}")

# Objective
if ir.objective:
    obj_terms = " + ".join([f"{term.coefficient}*v{term.var_id[:8]}"
                           for term in ir.objective.expression.terms])
    if ir.objective.expression.offset != 0:
        obj_terms += f" + {ir.objective.expression.offset}"
    print(f"\nObjective: {ir.objective.sense.value} {obj_terms}")

# Objective Coefficients
print(f"\nObjective Coefficients (obj_coeffs):")
for var_name, coeff in ir.obj_coeffs.items():
    print(f"  - {var_name}: {coeff}")

# Model Stats
print(f"\nModel Stats:")
for key, value in ir.stats.items():
    print(f"  - {key}: {value}")

# Assertions for verification
print("\n" + "=" * 60)
print("Verification Tests")
print("=" * 60)

# Test obj_coeffs
assert "x" in ir.obj_coeffs, "x should be in obj_coeffs"
assert "y" in ir.obj_coeffs, "y should be in obj_coeffs"
assert ir.obj_coeffs["x"] == 3.0, f"x coefficient should be 3.0, got {ir.obj_coeffs['x']}"
assert ir.obj_coeffs["y"] == 2.0, f"y coefficient should be 2.0, got {ir.obj_coeffs['y']}"
print("  [PASS] obj_coeffs extraction correct for scalar vars")

# Test indexed variables in obj_coeffs
assert "z[1]" in ir.obj_coeffs, "z[1] should be in obj_coeffs"
assert "z[2]" in ir.obj_coeffs, "z[2] should be in obj_coeffs"
assert "z[3]" in ir.obj_coeffs, "z[3] should be in obj_coeffs"
print("  [PASS] obj_coeffs extraction correct for indexed vars")

# Test initial_value
assert ir.variables["x"].initial_value == 5.0, "x initial_value should be 5.0"
assert ir.variables["y"].initial_value == 3.0, "y initial_value should be 3.0"
assert ir.variables["z[1]"].initial_value == 10.0, "z[1] initial_value should be 10.0"
print("  [PASS] initial_value extraction correct")

# Test indexed variable structure
assert ir.variables["z[1]"].group_name == "z", "z[1] group_name should be 'z'"
assert ir.variables["z[2]"].indices == [2], "z[2] indices should be [2]"
print("  [PASS] indexed variable group_name/indices correct")

# Test range constraint
range_cons = [c for c in ir.constraints.values() if c.sense.value == "RANGE"]
assert len(range_cons) >= 1, "Should have at least 1 range constraint"
range_con = range_cons[0]
assert range_con.rhs_lower == 5.0, f"Range lower should be 5.0, got {range_con.rhs_lower}"
assert range_con.rhs == 20.0, f"Range upper should be 20.0, got {range_con.rhs}"
print("  [PASS] range constraint extraction correct")

# Test SOS constraints
assert len(ir.sos_constraints) >= 1, "Should have at least 1 SOS constraint"
sos_con = list(ir.sos_constraints.values())[0]
assert sos_con.sos_type.value == "SOS1", f"SOS type should be SOS1, got {sos_con.sos_type.value}"
assert len(sos_con.var_ids) == 3, f"SOS should have 3 variables, got {len(sos_con.var_ids)}"
print("  [PASS] SOS1 constraint extraction correct")

# Test obj_coeffs type consistency
assert isinstance(ir.obj_coeffs, dict), "obj_coeffs should be a dict"
assert all(isinstance(k, str) for k in ir.obj_coeffs.keys()), "obj_coeffs keys should be strings"
assert all(isinstance(v, float) for v in ir.obj_coeffs.values()), "obj_coeffs values should be floats"
print("  [PASS] obj_coeffs type consistency correct")

print("\n" + "=" * 60)
print("All Pyomo IR tests PASSED!")
print("=" * 60)

# Export IR as JSON for comparison (truncated)
import json
ir_dict = ir.model_dump()
print("\n" + "=" * 60)
print("IR as JSON (truncated):")
print("=" * 60)
json_output = json.dumps(ir_dict, indent=2, default=str)
lines = json_output.split('\n')
print('\n'.join(lines[:50]))
if len(lines) > 50:
    print(f"... ({len(lines) - 50} more lines)")
