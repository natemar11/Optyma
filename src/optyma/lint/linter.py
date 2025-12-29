from typing import List
from .static_checks import StaticChecks
from ..core.base import AbstractAdapter

class ModelLinter:
    def __init__(self, adapter: AbstractAdapter):
        self.adapter = adapter

    def run_all_checks(self) -> List[str]:
        warnings = []
        
        # Now we pass the adapter itself, which holds the abstraction
        print("    > Running Big-M Check...")
        warnings.extend(StaticChecks.check_big_m(self.adapter))
        
        print("    > Running Bound Check...")
        warnings.extend(StaticChecks.check_unbounded_vars(self.adapter))
             
        return warnings