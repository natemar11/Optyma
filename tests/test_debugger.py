"""Tests for the conflict hunter/debugger functionality."""
import pulp
import optyma


def test_infeasibility():
    """Test conflict detection for infeasible models."""
    print("--- TESTING CONFLICT HUNTER ---")
    
    # 1. Create a BROKEN model
    prob = pulp.LpProblem("Broken_Model", pulp.LpMaximize)
    x = pulp.LpVariable("x", lowBound=0)
    
    prob += x, "Objective"
    
    # CONFLICT: x cannot be greater than 10 AND less than 5 at the same time
    prob += x >= 10, "Constraint_Lower_Limit"
    prob += x <= 5,  "Constraint_Upper_Limit"
    
    # 2. Solve with Optyma (auto_debug is True by default)
    result = optyma.solve(prob)
    
    # 3. Assertions (for your sanity)
    assert result.status == optyma.core.types.SolverStatus.INFEASIBLE
    print("Test Complete.")


if __name__ == "__main__":
    test_infeasibility()

