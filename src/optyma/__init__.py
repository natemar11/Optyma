from enum import auto
import pulp as pl
from .core.types import OptymaResult, SolverStatus
from .adapters.pulp_adapter import PulpAdapter
from .debug.hunter import ConflictHunter

def solve(model, auto_debug: bool = True) -> OptymaResult:
    """
    The main entry point - wraps solve function for opt libraries
    Usage:
        import optyma
        result = optyma.solve(my_pulp_model)
    """
    adapter = None

    #Detect library
    if isinstance(model, pl.LpProblem):
        adapter = PulpAdapter(model)
    else:
        raise NotImplementedError("Currently only PuLP models are supported")
    
    result = adapter.solve()

    #Auto-debug - tbd
    if auto_debug and result.status == SolverStatus.INFEASIBLE:
        print("Debugging")
        hunter = ConflictHunter(adapter)
        report = hunter.diagnose()

        if report.conflict_found:
            print("The following constraints are not allowing feasibility")
            for c in report.conflicting_constraints:
                print(c)
        else:
            print(report.expanation)

    return result