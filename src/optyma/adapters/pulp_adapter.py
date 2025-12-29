import pulp as pl
import time
from typing import Dict, Any, Optional, List
from ..core.base import AbstractAdapter
from ..core.types import OptymaResult, SolverStatus, VariableInfo

class PulpAdapter(AbstractAdapter):
    def __init__(self, model: pl.LpProblem):
        self.model = model
        self._relaxed_constraints: Dict[str, pl.LpConstraint] = {}

    def solve(self) -> OptymaResult:
        start_time = time.time()

        #Run native pulp solve
        #Solver and messaging options to be updated later - can be params in CLI method
        status_code = self.model.solve(pl.PULP_CBC_CMD(msg=False))
        duration = time.time() - start_time

        status_map = {
            pl.LpStatusOptimal: SolverStatus.OPTIMAL,
            pl.LpStatusInfeasible: SolverStatus.INFEASIBLE,
            pl.LpStatusUnbounded: SolverStatus.UNBOUNDED,
            pl.LpStatusUndefined: SolverStatus.UNDEFINED,
            pl.LpStatusNotSolved: SolverStatus.ERROR
        }
        final_status = status_map.get(status_code, SolverStatus.UNDEFINED)

        obj_val = None
        if final_status in [SolverStatus.OPTIMAL, SolverStatus.FEASIBLE]:
            obj_val = pl.value(self.model.objective)

        #Solver name is a placeholder - will allow all solvers compatible with pulp
        return OptymaResult(
            status=final_status,
            obj_value=obj_val,
            solve_time=duration,
            solver_name = "PuLP-CBC"
        )
    
    def get_constraints(self) -> Dict[str, pl.LpConstraint]:
        return self.model.constraints

    def relax_constraint(self, name: str) -> None:
        #No deactivate method from pulp, so need to investigate this further
        if name in self.model.constraints:
            self._relaxed_constraints[name] = self.model.constraints[name]
            del self.model.constraints[name]

    def restore_constraint(self, name: str) -> None:
        if name in self._relaxed_constraints:
            self.model.constraints[name] = self._relaxed_constraints[name]
            del self._relaxed_constraints[name]

    def get_model_name(self) -> str:
        return self.model.name

    def get_constraint_coeffs(self, name: str) -> Dict[str, float]:
        """
        Extract all coefficients from a PuLP constraint
        """
        if name not in self.model.constraints:
            return {}

        constraint = self.model.constraints[name]
        return {var.name: coeff for var, coeff in constraint.items()}

    def get_variables(self) -> List[VariableInfo]:
        """ 
        Extract all vars and their bounds from PuLP
        """
        vars = []
        for var in self.model.variables():
            lb = float('inf') if var.lowBound is None else var.lowBound
            ub = float('inf') if var.upBound is None else var.upBound

            vars.append(
                VariableInfo(
                    name=var.name,
                    low_bound = lb,
                    up_bound = ub
                )
            )
        return vars