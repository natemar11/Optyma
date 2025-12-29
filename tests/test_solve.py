"""Tests for the main solve function."""
import pulp
import optyma


def test_wrapper():
    """Test basic solve functionality with a simple PuLP model."""
    # 1. Create a simple PuLP model
    prob = pulp.LpProblem("Test_Model", pulp.LpMaximize)
    x = pulp.LpVariable("x", lowBound=0)
    
    prob += x + 5  # Objective
    prob += x <= 10, "Constraint_Max"
    
    # 2. Use Optyma to solve it
    print("Running Optyma Solve...")
    result = optyma.solve(prob)
    
    # 3. Verify
    print(f"Status: {result.status}")
    print(f"Objective: {result.obj_value}")
    
    assert result.status == optyma.core.types.SolverStatus.OPTIMAL
    assert result.obj_value == 15.0
    print("✅ Optyma Wrapper Test Passed!")


if __name__ == "__main__":
    test_wrapper()

