"""Adapters for different optimization libraries."""
from .pulp_adapter import PulpAdapter

# Try to import optional adapters
try:
    from .pyomo_adapter import PyomoAdapter
    _PYOMO_AVAILABLE = True
except ImportError:
    _PYOMO_AVAILABLE = False

try:
    from .ortools_adapter import OrtoolsAdapter
    _ORTOOLS_AVAILABLE = True
except ImportError:
    _ORTOOLS_AVAILABLE = False

try:
    from .gurobi_adapter import GurobiAdapter
    _GUROBI_AVAILABLE = True
except ImportError:
    _GUROBI_AVAILABLE = False

__all__ = ["PulpAdapter"]

if _PYOMO_AVAILABLE:
    __all__.append("PyomoAdapter")

if _ORTOOLS_AVAILABLE:
    __all__.append("OrtoolsAdapter")

if _GUROBI_AVAILABLE:
    __all__.append("GurobiAdapter")

