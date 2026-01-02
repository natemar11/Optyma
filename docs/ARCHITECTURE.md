# Optyma Architecture

## Overview

Optyma is a debugging, monitoring, and intelligence platform for mathematical optimization. It provides a solver-agnostic intermediate representation (IR) that enables consistent analysis, debugging, and tooling across different optimization libraries.

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              User's Code                                     │
│   model = Model()                                                           │
│   x = model.addVar(...)                                                     │
│   model.addConstr(...)                                                      │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         Spies (Source Tracking)                             │
│   • Monkey patches library constructors                                     │
│   • Attaches _optyma_source metadata to objects                            │
│   • Captures file path, line number, function name                         │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                              Adapters                                        │
│   ┌──────────────┐  ┌──────────────┐  ┌──────────────┐                     │
│   │ PulpAdapter  │  │ PyomoAdapter │  │GurobiAdapter │                     │
│   └──────────────┘  └──────────────┘  └──────────────┘                     │
│   • Translate solver-specific models to Optyma IR                          │
│   • Implement AbstractAdapter interface                                     │
│   • Extract variables, constraints, objectives                             │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           Optyma IR                                          │
│   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │ OptymaModel                                                         │   │
│   │  ├── variables: Dict[str, Variable]                                 │   │
│   │  ├── constraints: Dict[str, Constraint]                             │   │
│   │  ├── sos_constraints: Dict[str, SOSConstraint]                      │   │
│   │  ├── indicator_constraints: Dict[str, IndicatorConstraint]          │   │
│   │  ├── objective: Optional[Objective]                                 │   │
│   │  ├── obj_coeffs: Dict[str, float]                                   │   │
│   │  └── stats: Dict[str, Any]                                          │   │
│   └─────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                        Analysis & Tools                                      │
│   • Static Analysis (linting)                                               │
│   • IIS Detection (infeasibility debugging)                                 │
│   • Solution Explainability                                                 │
│   • CLI Interface                                                           │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Data Flow

### 1. Model Loading

When a user script is loaded via the CLI:

```python
# src/optyma/main.py
def load_user_script(path: str) -> Any:
    activate_spies()  # Start source tracking
    # Import user's script
    # Extract model objects
    return model
```

### 2. Source Tracking (Spies)

The spy system monkey-patches library constructors to capture where model components are defined:

```python
# src/optyma/spies/base.py
class LibrarySpy:
    def capture_source(self) -> Dict:
        # Walk stack to find user code location
        return {
            "file_path": frame.filename,
            "line_number": frame.lineno,
            "fxn_name": frame.function,
            "code_snippet": source_line
        }
```

### 3. Adapter Translation

Each adapter translates library-specific objects to the universal IR:

```python
# src/optyma/adapters/pulp_adapter.py
class PulpAdapter(AbstractAdapter):
    def get_ir(self) -> OptymaModel:
        ir_vars = self._extract_variables()
        ir_cons = self._extract_constraints(ir_vars)
        ir_obj = self._extract_objective(ir_vars)
        obj_coeffs = self._build_obj_coeffs()
        return OptymaModel(...)
```

### 4. IR Structure

The IR uses Pydantic models for validation and serialization:

```python
# src/optyma/core/ir.py
class OptymaModel(BaseModel):
    name: str
    variables: Dict[str, Variable]
    constraints: Dict[str, Constraint]
    sos_constraints: Dict[str, SOSConstraint]
    indicator_constraints: Dict[str, IndicatorConstraint]
    objective: Optional[Objective]
    obj_coeffs: Dict[str, float]
    stats: Dict[str, Any]
```

## Design Decisions

### 1. IR as the Core Product

All analysis operates on the IR, never on framework-specific objects. This ensures:
- Consistent behavior across libraries
- Single implementation of analysis tools
- Easy addition of new library support

### 2. Thin Adapters

Adapters handle only translation logic:
- No business logic in adapters
- Framework detection is automatic
- Each adapter is independent

### 3. Explicit Over Implicit

The IR captures everything explicitly:
- Variable types, bounds, initial values
- Constraint senses, RHS values
- Source locations for debugging

### 4. Extensible Constraint Types

The IR supports multiple constraint types:
- **Constraint**: Standard linear constraints (LE, GE, EQ, RANGE)
- **SOSConstraint**: Special Ordered Sets (SOS1, SOS2)
- **IndicatorConstraint**: If-then constraints

### 5. Solver-Agnostic Stats

The `stats` field captures solver-specific metadata without polluting the core IR:

```python
stats = {
    "solver_library": "gurobi",
    "num_vars": 100,
    "num_constrs": 50,
    "num_sos": 2,
    "num_indicators": 1
}
```

## Component Responsibilities

### Core (`src/optyma/core/`)

| File | Responsibility |
|------|----------------|
| `ir.py` | Pydantic models for the IR schema |
| `types.py` | Result types (OptymaResult, SolverStatus) |
| `base.py` | AbstractAdapter interface |

### Adapters (`src/optyma/adapters/`)

| File | Responsibility |
|------|----------------|
| `pulp_adapter.py` | PuLP model translation |
| `pyomo_adapter.py` | Pyomo model translation |
| `gurobi_adapter.py` | Gurobi model translation |

### Spies (`src/optyma/spies/`)

| File | Responsibility |
|------|----------------|
| `base.py` | Source tracking via monkey patching |

## Extension Points

### Adding a New Adapter

1. Create `src/optyma/adapters/new_adapter.py`
2. Inherit from `AbstractAdapter`
3. Implement all required methods:
   - `get_ir()` → OptymaModel
   - `solve()` → OptymaResult
   - `get_constraints()` → Dict
   - `relax_constraint()` / `restore_constraint()`
   - `get_model_name()` → str
   - `get_constraint_coeffs()` → Dict
   - `get_variables()` → List[VariableInfo]

### Adding a New IR Feature

1. Add Pydantic model to `src/optyma/core/ir.py`
2. Update `OptymaModel` to include new field
3. Update each adapter to extract the new feature
4. Add tests to `tests/test_ir_features.py`

### Adding Analysis Tools

Analysis tools should:
1. Accept `OptymaModel` as input
2. Return structured results
3. Not depend on any specific solver library
