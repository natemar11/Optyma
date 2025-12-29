from abc import ABC, abstractmethod
from typing import Dict, Any, List
from .types import OptymaResult, VariableInfo

#All methods use a pass currently - to be updated later

class AbstractAdapter(ABC):
    """
    The universal solver interface from which all solver must inherit
    """

    @abstractmethod
    def solve(self) -> OptymaResult:
        """Run optimization and return standardized result"""
        pass

    @abstractmethod
    def get_constraints(self) -> Dict[str, Any]:
        """Return a dictionary of {name: constraint_obj}"""
        pass

    @abstractmethod
    def relax_constraint(self, name:str) -> None:
        """
        Temporarily relax (disable) a constraint
        Used by conflict hunter to isolate infeasibility
        """
        pass

    @abstractmethod
    def restore_constraint(self, name: str) -> None:
        """
        Reenable a previously relaxed constraint
        """
        pass

    @abstractmethod
    def get_model_name(self) -> str:
        """
        Returns the name of the model
        """
        pass

    @abstractmethod
    def get_constraint_coeffs(self, name: str) -> Dict[str, float]:
        """ 
        Return the linear coefficients of a specific constraint 
        """
        pass

    @abstractmethod
    def get_variables(self) -> List[VariableInfo]:
        """
        Returns a list of variables with their bounds
        """
        pass