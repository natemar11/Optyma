from logging import warning
import stat
from typing import List, Dict, Any
import pulp
from optyma.core.base import AbstractAdapter

class StaticChecks:

    @staticmethod
    def check_big_m(adapter: AbstractAdapter) -> List[str]:
        """
        Scans all constraints for coefficients that are either too large or
        too small
        """
        warnings = []
        MAX_COEFF = 1e6
        MIN_COEFF = 1e-4

        constraint_names = adapter.get_constraints().keys()

        for name in constraint_names:
            coeffs = adapter.get_constraint_coeffs(name)
            for var_name, val in coeffs.items():
                if abs(val) > MAX_COEFF:
                    warnings.append(
                        f"Constraint {name} has a very large coefficient ({val:.1E}) for variable {var_name}."
                    )
                elif abs(val) < MIN_COEFF:
                    warnings.append(
                        f"Constraint {name} has a tiny coefficient ({val:.1E}) for variable {var_name}."
                    )
        return warnings

    @staticmethod
    def check_unbounded_vars(adapter: AbstractAdapter) -> List[str]:
        """
        Checks for variables missing bounds
        """
        warnings = []
        variables = adapter.get_variables()

        for var in variables:
            if var.low_bound == float('-inf') and var.up_bound == float('inf'):
                warnings.append(
                    f"Variable '{var.name}' is completely unbounded (-Inf to +Inf). Is this intentional?"
                )
        return warnings