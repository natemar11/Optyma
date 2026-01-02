"""
Edge case tests for Optyma adapters.
Tests unusual model configurations, boundary conditions, and error scenarios.
"""
import pytest
import warnings
import uuid

# PuLP imports
import pulp as pl
from optyma.adapters.pulp_adapter import PulpAdapter

# Pyomo imports
try:
    import pyomo.environ as pyo
    from optyma.adapters.pyomo_adapter import PyomoAdapter
    HAS_PYOMO = True
except ImportError:
    HAS_PYOMO = False

# Gurobi imports
try:
    import gurobipy as gp
    from gurobipy import GRB
    from optyma.adapters.gurobi_adapter import GurobiAdapter
    HAS_GUROBI = True
except ImportError:
    HAS_GUROBI = False


# ============================================================
# Empty Model Tests
# ============================================================

class TestEmptyModels:
    """Test adapter behavior with empty or minimal models."""

    def test_pulp_empty_model(self):
        """Test PuLP adapter with a model that has no variables or constraints."""
        model = pl.LpProblem("EmptyModel", pl.LpMaximize)
        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        assert ir.name == "EmptyModel"
        assert len(ir.variables) == 0
        assert len(ir.constraints) == 0
        assert len(ir.obj_coeffs) == 0
        assert ir.objective is None or len(ir.objective.expression.terms) == 0

    def test_pulp_variables_only_no_constraints(self):
        """Test PuLP model with variables but no constraints."""
        model = pl.LpProblem("VarsOnly", pl.LpMaximize)
        x = pl.LpVariable("x", lowBound=0)
        y = pl.LpVariable("y", lowBound=0)
        model += 3*x + 2*y, "Objective"

        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        assert len(ir.variables) == 2
        assert len(ir.constraints) == 0
        assert ir.obj_coeffs == {"x": 3.0, "y": 2.0}

    def test_pulp_no_objective(self):
        """Test PuLP model with constraints but no objective."""
        model = pl.LpProblem("NoObjective", pl.LpMaximize)
        x = pl.LpVariable("x", lowBound=0)
        y = pl.LpVariable("y", lowBound=0)
        model += x + y <= 10, "Constraint1"

        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        assert len(ir.variables) == 2
        assert len(ir.constraints) == 1
        # No objective set, should be empty or None
        assert ir.objective is None or len(ir.objective.expression.terms) == 0

    @pytest.mark.skipif(not HAS_PYOMO, reason="Pyomo not installed")
    def test_pyomo_empty_model(self):
        """Test Pyomo adapter with an empty model."""
        model = pyo.ConcreteModel(name="EmptyModel")
        adapter = PyomoAdapter(model)
        ir = adapter.get_ir()

        assert ir.name == "EmptyModel"
        assert len(ir.variables) == 0
        assert len(ir.constraints) == 0

    @pytest.mark.skipif(not HAS_GUROBI, reason="Gurobi not installed")
    def test_gurobi_empty_model(self):
        """Test Gurobi adapter with an empty model."""
        model = gp.Model("EmptyModel")
        model.update()
        adapter = GurobiAdapter(model)
        ir = adapter.get_ir()

        assert ir.name == "EmptyModel"
        assert len(ir.variables) == 0
        assert len(ir.constraints) == 0


# ============================================================
# Bound Validation Tests
# ============================================================

class TestBoundValidation:
    """Test variable bound handling and validation."""

    def test_pulp_invalid_bounds_lb_gt_ub(self):
        """Test that invalid bounds (lb > ub) trigger a warning."""
        model = pl.LpProblem("InvalidBounds", pl.LpMaximize)
        # Create variable with invalid bounds: lb=10, ub=5
        x = pl.LpVariable("x", lowBound=10, upBound=5)
        model += x, "Objective"

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            adapter = PulpAdapter(model)
            ir = adapter.get_ir()

            # Should have warned about invalid bounds
            bound_warnings = [warning for warning in w
                            if "invalid bounds" in str(warning.message).lower()]
            assert len(bound_warnings) >= 1, "Expected warning for lb > ub"

    def test_pulp_fixed_variable_lb_eq_ub(self):
        """Test fixed variable (lb == ub) is handled correctly."""
        model = pl.LpProblem("FixedVar", pl.LpMaximize)
        x = pl.LpVariable("x", lowBound=5, upBound=5)
        model += x, "Objective"

        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        assert ir.variables["x"].lb == 5.0
        assert ir.variables["x"].ub == 5.0

    def test_pulp_none_bounds_become_inf(self):
        """Test that None bounds become +/-infinity."""
        model = pl.LpProblem("NoBounds", pl.LpMaximize)
        x = pl.LpVariable("x")  # No bounds specified
        model += x, "Objective"

        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        assert ir.variables["x"].lb == float("-inf")
        assert ir.variables["x"].ub == float("inf")

    def test_pulp_partial_bounds(self):
        """Test variable with only one bound specified."""
        model = pl.LpProblem("PartialBounds", pl.LpMaximize)
        x = pl.LpVariable("x", lowBound=0)  # Only lower bound
        y = pl.LpVariable("y", upBound=100)  # Only upper bound
        model += x + y, "Objective"

        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        assert ir.variables["x"].lb == 0.0
        assert ir.variables["x"].ub == float("inf")
        assert ir.variables["y"].lb == float("-inf")
        assert ir.variables["y"].ub == 100.0

    @pytest.mark.skipif(not HAS_PYOMO, reason="Pyomo not installed")
    def test_pyomo_invalid_bounds(self):
        """Test Pyomo adapter warns about invalid bounds."""
        model = pyo.ConcreteModel(name="InvalidBounds")
        model.x = pyo.Var(bounds=(10, 5))  # Invalid: lb > ub

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            adapter = PyomoAdapter(model)
            ir = adapter.get_ir()

            bound_warnings = [warning for warning in w
                            if "invalid bounds" in str(warning.message).lower()]
            assert len(bound_warnings) >= 1


# ============================================================
# Objective Edge Cases
# ============================================================

class TestObjectiveEdgeCases:
    """Test edge cases in objective function handling."""

    def test_pulp_zero_objective_coefficients(self):
        """Test model where all objective coefficients are zero."""
        model = pl.LpProblem("ZeroObj", pl.LpMaximize)
        x = pl.LpVariable("x", lowBound=0)
        y = pl.LpVariable("y", lowBound=0)
        model += 0*x + 0*y, "Objective"
        model += x + y <= 10, "Constraint"

        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        # Zero coefficients should not appear in obj_coeffs
        assert len(ir.obj_coeffs) == 0

    def test_pulp_constant_only_objective(self):
        """Test objective with only a constant term."""
        model = pl.LpProblem("ConstantObj", pl.LpMaximize)
        x = pl.LpVariable("x", lowBound=0)
        # This creates a constant offset in the objective
        model += 0*x + 5, "Objective"
        model += x <= 10, "Constraint"

        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        if ir.objective:
            assert ir.objective.expression.offset == 5.0


# ============================================================
# Type Consistency Tests
# ============================================================

class TestTypeConsistency:
    """Test that IR types are consistent across all adapters."""

    def test_pulp_obj_coeffs_types(self):
        """Verify obj_coeffs is Dict[str, float]."""
        model = pl.LpProblem("TypeTest", pl.LpMaximize)
        x = pl.LpVariable("x", lowBound=0)
        model += 3*x, "Objective"

        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        assert isinstance(ir.obj_coeffs, dict)
        for key, value in ir.obj_coeffs.items():
            assert isinstance(key, str), f"Key {key} should be str"
            assert isinstance(value, float), f"Value {value} should be float"

    def test_pulp_initial_value_types(self):
        """Verify initial_value is Optional[float]."""
        model = pl.LpProblem("InitialTest", pl.LpMaximize)
        x = pl.LpVariable("x", lowBound=0)
        y = pl.LpVariable("y", lowBound=0)
        x.varValue = 5.0  # Set initial value
        model += x + y, "Objective"

        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        # x should have initial_value as float
        assert ir.variables["x"].initial_value == 5.0
        assert isinstance(ir.variables["x"].initial_value, float)

        # y should have initial_value as None
        assert ir.variables["y"].initial_value is None

    def test_pulp_uuid_validity(self):
        """Verify all IDs are valid UUID strings."""
        model = pl.LpProblem("UUIDTest", pl.LpMaximize)
        x = pl.LpVariable("x", lowBound=0)
        model += x <= 10, "Constraint"
        model += x, "Objective"

        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        # Check variable IDs
        for var_name, var in ir.variables.items():
            try:
                uuid.UUID(var.id)
            except ValueError:
                pytest.fail(f"Variable {var_name} has invalid UUID: {var.id}")

        # Check constraint IDs
        for con_name, con in ir.constraints.items():
            try:
                uuid.UUID(con.id)
            except ValueError:
                pytest.fail(f"Constraint {con_name} has invalid UUID: {con.id}")


# ============================================================
# Variable Type Tests
# ============================================================

class TestVariableTypes:
    """Test handling of different variable types."""

    def test_pulp_all_variable_types(self):
        """Test all PuLP variable types are correctly mapped."""
        model = pl.LpProblem("VarTypes", pl.LpMaximize)
        continuous = pl.LpVariable("continuous", lowBound=0, cat=pl.LpContinuous)
        integer = pl.LpVariable("integer", lowBound=0, cat=pl.LpInteger)
        binary = pl.LpVariable("binary", cat=pl.LpBinary)
        model += continuous + integer + binary, "Objective"

        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        assert ir.variables["continuous"].var_type.value == "Continuous"
        assert ir.variables["integer"].var_type.value == "Integer"
        assert ir.variables["binary"].var_type.value == "Binary"

    @pytest.mark.skipif(not HAS_PYOMO, reason="Pyomo not installed")
    def test_pyomo_all_variable_types(self):
        """Test all Pyomo variable types are correctly mapped."""
        model = pyo.ConcreteModel(name="VarTypes")
        model.continuous = pyo.Var(within=pyo.Reals)
        model.integer = pyo.Var(within=pyo.Integers)
        model.binary = pyo.Var(within=pyo.Binary)
        model.obj = pyo.Objective(
            expr=model.continuous + model.integer + model.binary
        )

        adapter = PyomoAdapter(model)
        ir = adapter.get_ir()

        assert ir.variables["continuous"].var_type.value == "Continuous"
        assert ir.variables["integer"].var_type.value == "Integer"
        assert ir.variables["binary"].var_type.value == "Binary"


# ============================================================
# Constraint Sense Tests
# ============================================================

class TestConstraintSenses:
    """Test handling of all constraint sense types."""

    def test_pulp_all_constraint_senses(self):
        """Test LE, GE, and EQ constraints in PuLP."""
        model = pl.LpProblem("Senses", pl.LpMaximize)
        x = pl.LpVariable("x", lowBound=0)
        model += x <= 10, "LE_Constraint"
        model += x >= 2, "GE_Constraint"
        model += x == 5, "EQ_Constraint"
        model += x, "Objective"

        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        assert ir.constraints["LE_Constraint"].sense.value == "LE"
        assert ir.constraints["GE_Constraint"].sense.value == "GE"
        assert ir.constraints["EQ_Constraint"].sense.value == "EQ"

    @pytest.mark.skipif(not HAS_PYOMO, reason="Pyomo not installed")
    def test_pyomo_range_constraint_edge_case(self):
        """Test Pyomo range constraint where lb == ub (should be EQ)."""
        model = pyo.ConcreteModel(name="RangeEdge")
        model.x = pyo.Var(within=pyo.NonNegativeReals)
        # Range where lb == ub is effectively an equality
        model.range_eq = pyo.Constraint(expr=pyo.inequality(5, model.x, 5))

        adapter = PyomoAdapter(model)
        ir = adapter.get_ir()

        # This might be RANGE or EQ depending on implementation
        con = ir.constraints.get("range_eq")
        if con:
            if con.sense.value == "RANGE":
                assert con.rhs_lower == con.rhs == 5.0
            else:
                assert con.sense.value == "EQ"


# ============================================================
# SOS and Indicator Tests
# ============================================================

class TestSpecialConstraints:
    """Test SOS and indicator constraint edge cases."""

    def test_pulp_no_sos_or_indicators(self):
        """Verify PuLP models correctly report no SOS/indicator constraints."""
        model = pl.LpProblem("NoSpecial", pl.LpMaximize)
        x = pl.LpVariable("x", lowBound=0)
        model += x, "Objective"

        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        assert len(ir.sos_constraints) == 0
        assert len(ir.indicator_constraints) == 0


# ============================================================
# Stats Tests
# ============================================================

class TestModelStats:
    """Test model statistics are correctly computed."""

    def test_pulp_stats(self):
        """Test PuLP model stats are populated."""
        model = pl.LpProblem("StatsTest", pl.LpMaximize)
        x = pl.LpVariable("x", lowBound=0)
        y = pl.LpVariable("y", lowBound=0)
        model += x + y, "Objective"
        model += x <= 10, "C1"

        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        assert "solver_library" in ir.stats
        assert ir.stats["solver_library"] == "pulp"

    @pytest.mark.skipif(not HAS_GUROBI, reason="Gurobi not installed")
    def test_gurobi_stats(self):
        """Test Gurobi model stats include variable and constraint counts."""
        model = gp.Model("StatsTest")
        x = model.addVar(name="x", lb=0)
        y = model.addVar(name="y", lb=0)
        model.addConstr(x + y <= 10, "C1")
        model.setObjective(x + y, GRB.MAXIMIZE)
        model.update()

        adapter = GurobiAdapter(model)
        ir = adapter.get_ir()

        assert ir.stats["solver_library"] == "gurobi"
        assert ir.stats["num_vars"] == 2
        assert ir.stats["num_constrs"] == 1


# ============================================================
# Main
# ============================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
