"""
Test script for Gurobi model -> IR conversion.
Creates a comprehensive model and converts it to Optyma IR.
Includes tests for new IR features: obj_coeffs, initial_value, SOS, indicator constraints.
"""
import warnings
import gurobipy as gp
from gurobipy import GRB
from optyma.adapters.gurobi_adapter import GurobiAdapter

# Create a comprehensive model to test all Gurobi-specific features
model = gp.Model("TestProblem")

# Variables with objective coefficients set directly
x = model.addVar(name="x", lb=0, obj=3.0, vtype=GRB.CONTINUOUS)
y = model.addVar(name="y", lb=0, obj=2.0, vtype=GRB.CONTINUOUS)
z = model.addVar(name="z", lb=0, obj=0.0, vtype=GRB.INTEGER)  # No obj coefficient

# Binary variable for indicator constraint
active = model.addVar(name="active", vtype=GRB.BINARY)

# Variables for SOS constraint
s1 = model.addVar(name="s1", lb=0, vtype=GRB.CONTINUOUS)
s2 = model.addVar(name="s2", lb=0, vtype=GRB.CONTINUOUS)
s3 = model.addVar(name="s3", lb=0, vtype=GRB.CONTINUOUS)

model.update()

# Set MIP start values
x.Start = 5.0
y.Start = 3.0
z.Start = 2.0
s1.Start = 10.0
s2.Start = 0.0
s3.Start = 0.0

# Set objective sense
model.ModelSense = GRB.MAXIMIZE

# Constraints
model.addConstr(x + y <= 10, "Constraint1")
model.addConstr(2*x + y <= 15, "Constraint2")
model.addConstr(z <= 5, "IntConstraint")

# SOS1 Constraint: At most one of s1, s2, s3 can be non-zero
model.addSOS(GRB.SOS_TYPE1, [s1, s2, s3], [1, 2, 3])

# Indicator Constraint: If active = 1, then x >= 2
model.addGenConstrIndicator(active, 1, x >= 2, name="IndicatorCon")

model.update()

# Convert to IR (suppress SOS warnings)
with warnings.catch_warnings(record=True) as w:
    warnings.simplefilter("always")
    adapter = GurobiAdapter(model)
    ir = adapter.get_ir()

# Print IR summary
print("=" * 60)
print("Gurobi Model -> IR Conversion")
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
    terms_str = " + ".join([f"{term.coefficient}*v{term.var_id[:8]}"
                            for term in con.body.terms])
    if con.body.offset != 0:
        terms_str += f" + {con.body.offset}"
    print(f"  - {con_name}: {terms_str} {con.sense.value} {con.rhs}")

# SOS Constraints
print(f"\nSOS Constraints ({len(ir.sos_constraints)}):")
for name, sos in ir.sos_constraints.items():
    print(f"  - {name}: type={sos.sos_type.value}, vars={len(sos.var_ids)}, weights={sos.weights}")

# Indicator Constraints
print(f"\nIndicator Constraints ({len(ir.indicator_constraints)}):")
for name, ind in ir.indicator_constraints.items():
    print(f"  - {name}: if binary={ind.active_value}, then {ind.implied_constraint.sense.value} {ind.implied_constraint.rhs}")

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
assert "z" not in ir.obj_coeffs, "z should not be in obj_coeffs (coefficient is 0)"
print("  [PASS] obj_coeffs extraction correct")

# Test initial_value
assert ir.variables["x"].initial_value == 5.0, f"x initial_value should be 5.0, got {ir.variables['x'].initial_value}"
assert ir.variables["y"].initial_value == 3.0, f"y initial_value should be 3.0, got {ir.variables['y'].initial_value}"
assert ir.variables["z"].initial_value == 2.0, f"z initial_value should be 2.0, got {ir.variables['z'].initial_value}"
print("  [PASS] initial_value (MIP start) extraction correct")

# Test stats include new counts
assert "num_sos" in ir.stats, "stats should include num_sos"
assert "num_indicators" in ir.stats, "stats should include num_indicators"
print(f"  [PASS] stats includes num_sos={ir.stats['num_sos']}, num_indicators={ir.stats['num_indicators']}")

# Test indicator constraints
assert len(ir.indicator_constraints) >= 1, "Should have at least 1 indicator constraint"
ind_con = ir.indicator_constraints.get("IndicatorCon")
assert ind_con is not None, "IndicatorCon should exist"
assert ind_con.active_value == 1, f"active_value should be 1, got {ind_con.active_value}"
print("  [PASS] indicator constraint extraction correct")

# Test obj_coeffs type consistency
assert isinstance(ir.obj_coeffs, dict), "obj_coeffs should be a dict"
assert all(isinstance(k, str) for k in ir.obj_coeffs.keys()), "obj_coeffs keys should be strings"
assert all(isinstance(v, float) for v in ir.obj_coeffs.values()), "obj_coeffs values should be floats"
print("  [PASS] obj_coeffs type consistency correct")

print("\n" + "=" * 60)
print("All Gurobi IR tests PASSED!")
print("=" * 60)

# Test AbstractAdapter methods
print("\n" + "=" * 60)
print("Testing AbstractAdapter methods:")
print("=" * 60)
print(f"  get_model_name(): {adapter.get_model_name()}")
print(f"  get_constraints(): {list(adapter.get_constraints().keys())}")
print(f"  get_constraint_coeffs('Constraint1'): {adapter.get_constraint_coeffs('Constraint1')}")
print(f"  get_variables(): {[(v.name, v.cat) for v in adapter.get_variables()]}")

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
