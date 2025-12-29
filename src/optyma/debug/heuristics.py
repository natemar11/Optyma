from typing import List
from unittest import result
from ..core.base import AbstractAdapter
from ..core.types import SolverStatus


class Heuristics:
    @staticmethod
    def iterative_deletion(adapter: AbstractAdapter) -> List[str]:
        """
        Identifies conflicting constraints by relaxing them one by one. 
        Returns a list of constraint names that, when removed, make the model feasible.
        """
        #Only fixes if one constraint is causing an issue
        conflicts = []

        constraints = adapter.get_constraints()
        constr_names = list(constraints.keys())
       
        for name in constr_names:
            adapter.relax_constraint(name)
            result = adapter.solve()

            #Check to see if problem constraint
            if result.status in [SolverStatus.OPTIMAL, SolverStatus.FEASIBLE]:
                conflicts.append(name)

            adapter.restore_constraint(name)
        return conflicts
    




