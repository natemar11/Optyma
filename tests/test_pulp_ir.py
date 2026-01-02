"""
Test script for PuLP model -> IR conversion.
Creates a simple linear programming problem and converts it to Optyma IR.
Includes tests for new IR features: obj_coeffs, initial_value, SOS, indicators.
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
z = pl.LpVariable("z", lowBound=0, cat=pl.LpInteger)  # Integer variable for MIP start test

# Set initial values (MIP start hints)
x.varValue = 5.0
y.varValue = 3.0
z.varValue = 2.0

# Objective (z has coefficient 0 - tests obj_coeffs filtering)
model += 3*x + 2*y, "Objective"

# Constraints
model += x + y <= 10, "Constraint1"
model += 2*x + y <= 15, "Constraint2"
model += z <= 5, "IntConstraint"

# Convert to IR
adapter = PulpAdapter(model)
ir = adapter.get_ir()

# Print IR summary
print("=" * 60)
print("PuLP Model -> IR Conversion")
print("=" * 60)
print(f"\nModel Name: {ir.name}")

# Variables with new fields
print(f"\nVariables ({len(ir.variables)}):")
for var_name, var in ir.variables.items():
    init_str = f", initial={var.initial_value}" if var.initial_value is not None else ""
    print(f"  - {var_name}: type={var.var_type.value}, bounds=[{var.lb}, {var.ub}]{init_str}")

# Constraints
print(f"\nConstraints ({len(ir.constraints)}):")
for con_name, con in ir.constraints.items():
    # Build constraint string representation
    terms_str = " + ".join([f"{term.coefficient}*v{term.var_id[:8]}"
                            for term in con.body.terms])
    if con.body.offset != 0:
        terms_str += f" + {con.body.offset}"
    print(f"  - {con_name}: {terms_str} {con.sense.value} {con.rhs}")

# Objective
if ir.objective:
    obj_terms = " + ".join([f"{term.coefficient}*v{term.var_id[:8]}"
                           for term in ir.objective.expression.terms])
    if ir.objective.expression.offset != 0:
        obj_terms += f" + {ir.objective.expression.offset}"
    print(f"\nObjective: {ir.objective.sense.value} {obj_terms}")

# NEW: Objective Coefficients
print(f"\nObjective Coefficients (obj_coeffs):")
for var_name, coeff in ir.obj_coeffs.items():
    print(f"  - {var_name}: {coeff}")

# NEW: SOS Constraints (should be empty for PuLP)
print(f"\nSOS Constraints: {len(ir.sos_constraints)}")
if ir.sos_constraints:
    for name, sos in ir.sos_constraints.items():
        print(f"  - {name}: type={sos.sos_type.value}")

# NEW: Indicator Constraints (should be empty for PuLP)
print(f"\nIndicator Constraints: {len(ir.indicator_constraints)}")
if ir.indicator_constraints:
    for name, ind in ir.indicator_constraints.items():
        print(f"  - {name}: active_value={ind.active_value}")

# NEW: Stats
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
print("  [PASS] obj_coeffs extraction correct")

# Test initial_value
assert ir.variables["x"].initial_value == 5.0, "x initial_value should be 5.0"
assert ir.variables["y"].initial_value == 3.0, "y initial_value should be 3.0"
assert ir.variables["z"].initial_value == 2.0, "z initial_value should be 2.0"
print("  [PASS] initial_value extraction correct")

# Test SOS/Indicator are empty (PuLP doesn't support)
assert len(ir.sos_constraints) == 0, "PuLP should have no SOS constraints"
assert len(ir.indicator_constraints) == 0, "PuLP should have no indicator constraints"
print("  [PASS] SOS and indicator constraints empty (as expected for PuLP)")

# Test obj_coeffs type
assert isinstance(ir.obj_coeffs, dict), "obj_coeffs should be a dict"
assert all(isinstance(k, str) for k in ir.obj_coeffs.keys()), "obj_coeffs keys should be strings"
assert all(isinstance(v, float) for v in ir.obj_coeffs.values()), "obj_coeffs values should be floats"
print("  [PASS] obj_coeffs type consistency correct")

print("\n" + "=" * 60)
print("All PuLP IR tests PASSED!")
print("=" * 60)

# Export IR as JSON for comparison
import json
ir_dict = ir.model_dump()
print("\n" + "=" * 60)
print("IR as JSON (truncated):")
print("=" * 60)
# Only print first 50 lines to keep output manageable
json_output = json.dumps(ir_dict, indent=2, default=str)
lines = json_output.split('\n')
print('\n'.join(lines[:50]))
if len(lines) > 50:
    print(f"... ({len(lines) - 50} more lines)")
