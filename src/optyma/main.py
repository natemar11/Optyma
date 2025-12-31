import sys
import importlib
import inspect
from optyma.spies.base import LibrarySpy

def activate_spies():
    """Activate spies for all optimization libraries"""
    # Patch pulp
    try:
        import pulp
        LibrarySpy(pulp.LpVariable, "__init__").patch()
        LibrarySpy(pulp.LpConstraint, "__init__").patch()
    except ImportError:
        pass

    #Patch pyomo
    try:
        import pyomo.environ as pyo
        #Var is the container, this is used when model.x = Var() is used
        from pyomo.core.base.var import Var
        from pyomo.core.base.constraint import Constraint

        LibrarySpy(Var, "__init__").patch()
        LibrarySpy(Constraint, "__init__").patch()
    except ImportError:
        pass

def load_user_script(file_path):
    """Load and execute a user's optimization script"""
    activate_spies()

    #Import user code dynamically
    spec = importlib.util.spec_from_file_location("user_script", file_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["user_script"] = module
    spec.loader.exec_module(module)

    return extract_model(module) #TODO: Implement this function

def extract_model(module):
    """
    Scans the loaded module for a variable that looks like an optimization model
    Returns and Adapter instance wrapping the model
    """
    #Check for PuLP model
    try:
        import pulp
        #Find all LpProblem instances
        for name, obj in vars(module).items():
            if isinstance(obj, pulp.LpProblem):
                #Import adapter
                from optyma.adapters.pulp_adapter import PulpAdapter
                return PulpAdapter(obj)
    except ImportError:
        pass

    try:
        import pyomo.environ as pyo
        from pyomo.core.base.block import BlockData
        #Find ConcreteModel or AbstractModel instances
        for name, obj in vars(module).items():
            if isinstance(obj, (pyo.ConcreteModel, pyo.AbstractModel, BlockData)):
                from optyma.adapters.pyomo_adapter import PyomoAdapter
                return PyomoAdapter(obj)
    except ImportError:
        pass

    raise ValueError(
        f"Could not find a PuLP or Pyomo model in {module.__name__}. "
        "Did you define a model with 'model = LpProblem()' or 'model = ConcreteModel()'?"
    )