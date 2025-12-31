"""Optyma - A unified wrapper for optimization libraries with debugging and linting capabilities."""

import pulp as pl
from .core.types import OptymaResult, SolverStatus
from .adapters.pulp_adapter import PulpAdapter

# Try to import Pyomo adapter (optional dependency)
try:
    import pyomo.environ as pyo
    from .adapters.pyomo_adapter import PyomoAdapter
    _PYOMO_AVAILABLE = True
except ImportError:
    _PYOMO_AVAILABLE = False

# Try to import debug tools (may not exist yet)
try:
    from .debug.hunter import ConflictHunter
    _DEBUG_AVAILABLE = True
except ImportError:
    _DEBUG_AVAILABLE = False
    ConflictHunter = None

__all__ = ["solve", "OptymaResult", "SolverStatus", "PulpAdapter"]

if _PYOMO_AVAILABLE:
    __all__.append("PyomoAdapter")

def solve(model, auto_debug: bool = True) -> OptymaResult:
    """
    The main entry point - wraps solve function for opt libraries.
    
    Usage:
        import optyma
        result = optyma.solve(my_pulp_model)
    
    Args:
        model: Optimization model (PuLP LpProblem or Pyomo ConcreteModel)
        auto_debug: If True, automatically debug infeasible models
    
    Returns:
        OptymaResult with solution status and objective value
    """
    adapter = None

    # Detect library - PuLP
    if isinstance(model, pl.LpProblem):
        adapter = PulpAdapter(model)
    # Detect library - Pyomo
    elif _PYOMO_AVAILABLE and isinstance(model, (pyo.ConcreteModel, pyo.AbstractModel)):
        adapter = PyomoAdapter(model)
    else:
        raise NotImplementedError(
            f"Unsupported model type: {type(model)}. "
            "Currently supports PuLP LpProblem and Pyomo ConcreteModel/AbstractModel."
        )
    
    result = adapter.solve()

    # Auto-debug for infeasible models
    if auto_debug and result.status == SolverStatus.INFEASIBLE and _DEBUG_AVAILABLE:
        print("Debugging infeasible model...")
        try:
            hunter = ConflictHunter(adapter)
            report = hunter.diagnose()

            if report.conflict_found:
                print("The following constraints are causing infeasibility:")
                for c in report.conflicting_constraints:
                    print(f"  - {c}")
            else:
                print(report.explanation)
        except Exception as e:
            print(f"Debugging failed: {e}")

    return result