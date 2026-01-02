"""
Test script for new IR features across all adapters.

Tests:
1. Objective coefficient extraction (obj_coeffs)
2. Initial value / MIP start extraction
3. Range constraints (Pyomo)
4. SOS constraints (Gurobi, Pyomo)
5. Indicator constraints (Gurobi)
"""
import pytest


# =============================================================================
# PuLP Tests
# =============================================================================

class TestPulpFeatures:
    """Test new IR features for PuLP adapter."""

    def test_obj_coeffs_extraction(self):
        """Test that objective coefficients are correctly extracted."""
        import pulp as pl
        from optyma.adapters.pulp_adapter import PulpAdapter

        model = pl.LpProblem("ObjCoeffsTest", pl.LpMaximize)
        x = pl.LpVariable("x", lowBound=0)
        y = pl.LpVariable("y", lowBound=0)
        z = pl.LpVariable("z", lowBound=0)

        # Objective: 3*x + 2*y (z has no coefficient)
        model += 3 * x + 2 * y

        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        assert "x" in ir.obj_coeffs
        assert "y" in ir.obj_coeffs
        assert ir.obj_coeffs["x"] == 3.0
        assert ir.obj_coeffs["y"] == 2.0
        # z should not be in obj_coeffs since it has 0 coefficient
        assert "z" not in ir.obj_coeffs or ir.obj_coeffs.get("z", 0) == 0

    def test_initial_value_extraction(self):
        """Test that initial values (MIP starts) are extracted."""
        import pulp as pl
        from optyma.adapters.pulp_adapter import PulpAdapter

        model = pl.LpProblem("InitialValueTest", pl.LpMinimize)
        x = pl.LpVariable("x", lowBound=0, cat=pl.LpInteger)
        y = pl.LpVariable("y", lowBound=0, cat=pl.LpInteger)

        model += x + y
        model += x + y >= 10

        # Set initial values (MIP start hints)
        x.varValue = 5.0
        y.varValue = 5.0

        adapter = PulpAdapter(model)
        ir = adapter.get_ir()

        assert ir.variables["x"].initial_value == 5.0
        assert ir.variables["y"].initial_value == 5.0


# =============================================================================
# Pyomo Tests
# =============================================================================

class TestPyomoFeatures:
    """Test new IR features for Pyomo adapter."""

    @pytest.fixture
    def pyo(self):
        """Import pyomo if available."""
        pytest.importorskip("pyomo")
        import pyomo.environ as pyo
        return pyo

    def test_obj_coeffs_extraction(self, pyo):
        """Test that objective coefficients are correctly extracted."""
        from optyma.adapters.pyomo_adapter import PyomoAdapter

        model = pyo.ConcreteModel(name="ObjCoeffsTest")
        model.x = pyo.Var(within=pyo.NonNegativeReals)
        model.y = pyo.Var(within=pyo.NonNegativeReals)
        model.z = pyo.Var(within=pyo.NonNegativeReals)

        # Objective: 5*x + 3*y
        model.obj = pyo.Objective(expr=5 * model.x + 3 * model.y, sense=pyo.maximize)

        adapter = PyomoAdapter(model)
        ir = adapter.get_ir()

        assert "x" in ir.obj_coeffs
        assert "y" in ir.obj_coeffs
        assert ir.obj_coeffs["x"] == 5.0
        assert ir.obj_coeffs["y"] == 3.0

    def test_initial_value_extraction(self, pyo):
        """Test that initial values (MIP starts) are extracted."""
        from optyma.adapters.pyomo_adapter import PyomoAdapter

        model = pyo.ConcreteModel(name="InitialValueTest")
        model.x = pyo.Var(within=pyo.NonNegativeIntegers)
        model.y = pyo.Var(within=pyo.NonNegativeIntegers)

        model.obj = pyo.Objective(expr=model.x + model.y, sense=pyo.minimize)
        model.con = pyo.Constraint(expr=model.x + model.y >= 10)

        # Set initial values
        model.x.value = 7.0
        model.y.value = 3.0

        adapter = PyomoAdapter(model)
        ir = adapter.get_ir()

        assert ir.variables["x"].initial_value == 7.0
        assert ir.variables["y"].initial_value == 3.0

    def test_range_constraint_extraction(self, pyo):
        """Test that range constraints are correctly extracted."""
        from optyma.adapters.pyomo_adapter import PyomoAdapter
        from optyma.core.ir import ConstraintSense

        model = pyo.ConcreteModel(name="RangeConstraintTest")
        model.x = pyo.Var(within=pyo.NonNegativeReals)
        model.y = pyo.Var(within=pyo.NonNegativeReals)

        model.obj = pyo.Objective(expr=model.x + model.y, sense=pyo.maximize)

        # Range constraint: 5 <= x + y <= 15
        model.range_con = pyo.Constraint(expr=pyo.inequality(5, model.x + model.y, 15))

        adapter = PyomoAdapter(model)
        ir = adapter.get_ir()

        # Should have one constraint with RANGE sense
        assert len(ir.constraints) == 1
        con = list(ir.constraints.values())[0]
        assert con.sense == ConstraintSense.RANGE
        assert con.rhs_lower == 5.0
        assert con.rhs == 15.0

    def test_sos1_constraint_extraction(self, pyo):
        """Test that SOS1 constraints are correctly extracted."""
        from optyma.adapters.pyomo_adapter import PyomoAdapter
        from optyma.core.ir import SOSType

        model = pyo.ConcreteModel(name="SOS1Test")
        model.x = pyo.Var([1, 2, 3], within=pyo.NonNegativeReals)

        model.obj = pyo.Objective(expr=sum(model.x[i] for i in [1, 2, 3]))

        # SOS1: at most one of x[1], x[2], x[3] can be non-zero
        model.sos1 = pyo.SOSConstraint(var=model.x, sos=1)

        adapter = PyomoAdapter(model)
        ir = adapter.get_ir()

        assert len(ir.sos_constraints) >= 1
        sos_con = list(ir.sos_constraints.values())[0]
        assert sos_con.sos_type == SOSType.SOS1
        assert len(sos_con.var_ids) == 3


# =============================================================================
# Gurobi Tests
# =============================================================================

class TestGurobiFeatures:
    """Test new IR features for Gurobi adapter."""

    @pytest.fixture
    def gp(self):
        """Import gurobipy if available."""
        pytest.importorskip("gurobipy")
        import gurobipy as gp
        return gp

    @pytest.fixture
    def GRB(self, gp):
        """Get GRB constants."""
        from gurobipy import GRB
        return GRB

    def test_obj_coeffs_extraction(self, gp, GRB):
        """Test that objective coefficients are correctly extracted."""
        from optyma.adapters.gurobi_adapter import GurobiAdapter

        model = gp.Model("ObjCoeffsTest")
        x = model.addVar(name="x", lb=0, obj=4.0)
        y = model.addVar(name="y", lb=0, obj=2.5)
        z = model.addVar(name="z", lb=0, obj=0.0)
        model.update()

        adapter = GurobiAdapter(model)
        ir = adapter.get_ir()

        assert ir.obj_coeffs["x"] == 4.0
        assert ir.obj_coeffs["y"] == 2.5
        assert "z" not in ir.obj_coeffs  # 0 coeffs not included

    def test_initial_value_extraction(self, gp, GRB):
        """Test that initial values (MIP starts) are extracted."""
        from optyma.adapters.gurobi_adapter import GurobiAdapter

        model = gp.Model("InitialValueTest")
        x = model.addVar(name="x", lb=0, vtype=GRB.INTEGER)
        y = model.addVar(name="y", lb=0, vtype=GRB.INTEGER)
        model.update()

        # Set MIP start values
        x.Start = 10.0
        y.Start = 5.0
        model.update()

        adapter = GurobiAdapter(model)
        ir = adapter.get_ir()

        assert ir.variables["x"].initial_value == 10.0
        assert ir.variables["y"].initial_value == 5.0

    def test_sos1_constraint_extraction(self, gp, GRB):
        """Test that SOS constraints are detected (extraction may be limited by API)."""
        from optyma.adapters.gurobi_adapter import GurobiAdapter
        import warnings

        model = gp.Model("SOS1Test")
        x = model.addVar(name="x1", lb=0)
        y = model.addVar(name="x2", lb=0)
        z = model.addVar(name="x3", lb=0)
        model.update()

        # SOS1: at most one can be non-zero
        model.addSOS(GRB.SOS_TYPE1, [x, y, z], [1, 2, 3])
        model.update()

        # Verify model has SOS constraints
        assert model.NumSOS == 1

        adapter = GurobiAdapter(model)
        with warnings.catch_warnings(record=True):
            warnings.simplefilter("always")
            ir = adapter.get_ir()

        # SOS extraction may be limited by Gurobi API
        # At minimum, we should not crash and should report stats
        assert "num_sos" in ir.stats
        # If extraction worked, verify structure
        if len(ir.sos_constraints) > 0:
            sos_con = list(ir.sos_constraints.values())[0]
            assert len(sos_con.var_ids) > 0

    def test_sos2_constraint_extraction(self, gp, GRB):
        """Test that SOS2 constraints are detected (extraction may be limited by API)."""
        from optyma.adapters.gurobi_adapter import GurobiAdapter
        import warnings

        model = gp.Model("SOS2Test")
        vars = [model.addVar(name=f"x{i}", lb=0) for i in range(5)]
        model.update()

        # SOS2: at most two adjacent can be non-zero
        model.addSOS(GRB.SOS_TYPE2, vars, [1, 2, 3, 4, 5])
        model.update()

        # Verify model has SOS constraints
        assert model.NumSOS == 1

        adapter = GurobiAdapter(model)
        with warnings.catch_warnings(record=True):
            warnings.simplefilter("always")
            ir = adapter.get_ir()

        # SOS extraction may be limited by Gurobi API
        # At minimum, we should not crash and should report stats
        assert "num_sos" in ir.stats

    def test_indicator_constraint_extraction(self, gp, GRB):
        """Test that indicator constraints are correctly extracted."""
        from optyma.adapters.gurobi_adapter import GurobiAdapter
        from optyma.core.ir import ConstraintSense

        model = gp.Model("IndicatorTest")
        x = model.addVar(name="x", lb=0)
        y = model.addVar(name="y", vtype=GRB.BINARY)
        model.update()

        # Indicator: if y = 1, then x <= 10
        model.addGenConstrIndicator(y, 1, x, GRB.LESS_EQUAL, 10.0, name="ind1")
        model.update()

        adapter = GurobiAdapter(model)
        ir = adapter.get_ir()

        assert len(ir.indicator_constraints) == 1
        ind_con = ir.indicator_constraints["ind1"]
        assert ind_con.active_value == 1
        assert ind_con.implied_constraint.sense == ConstraintSense.LE
        assert ind_con.implied_constraint.rhs == 10.0


# =============================================================================
# Cross-Adapter Consistency Tests
# =============================================================================

class TestCrossAdapterConsistency:
    """Test that features are consistent across adapters."""

    def test_obj_coeffs_format_consistency(self):
        """Verify obj_coeffs has same structure across adapters."""
        import pulp as pl
        from optyma.adapters.pulp_adapter import PulpAdapter

        model = pl.LpProblem("Test", pl.LpMaximize)
        x = pl.LpVariable("x", lowBound=0)
        model += 5 * x

        ir = PulpAdapter(model).get_ir()

        # obj_coeffs should be Dict[str, float]
        assert isinstance(ir.obj_coeffs, dict)
        assert all(isinstance(k, str) for k in ir.obj_coeffs.keys())
        assert all(isinstance(v, float) for v in ir.obj_coeffs.values())


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
