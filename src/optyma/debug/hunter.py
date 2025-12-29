from .heuristics import Heuristics
from ..core.base import AbstractAdapter
from ..core.types import ConflictReport, SolverStatus

class ConflictHunter:
    def __init__(self, adapter: AbstractAdapter):
        self.adapter = adapter

    def diagnose(self) -> ConflictReport:
        """
        Main entryway, checks status and runs heuristics, if needed
        """

        init_result = self.adapter.solve()

        if init_result.status in [SolverStatus.OPTIMAL, SolverStatus.FEASIBLE]:
            return ConflictReport(
                is_infeasible=False,
                explanation="Model already feasible"
            )

        #Run heuristic if infeasible
        conflicts = Heuristics.iterative_deletion(self.adapter)

        if conflicts:
            return ConflictReport(
                is_infeasible=True,
                conflict_found=True,
                conflicting_constraints=conflicts,
                explanation=f"Found {len(conflicts)} constraint(s) causing infeasibility."
            )
        else:
            return ConflictReport(
                is_infeasible=True,
                conflict_found=False,
                explanation="Could not isolate a single constraint. Complex multi-dependency conflict detected."
            )