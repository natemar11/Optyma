# Optyma

A unified wrapper for optimization libraries (PuLP, Pyomo, OR-Tools) with built-in debugging and linting capabilities.

## Features

- **Unified Interface**: Solve optimization models from multiple libraries with a single API
- **Auto-Debugging**: Automatically diagnose infeasible models and identify conflicting constraints
- **Linting**: Static analysis tools to catch common optimization modeling errors
- **Extensible**: Easy to add support for new optimization libraries

## Installation

```bash
pip install optyma
```

### Optional Dependencies

For Pyomo support:
```bash
pip install optyma[pyomo]
```

For OR-Tools support:
```bash
pip install optyma[ortools]
```

For all optional dependencies:
```bash
pip install optyma[all]
```

## Quick Start

```python
import pulp
import optyma

# Create a PuLP model
prob = pulp.LpProblem("MyProblem", pulp.LpMaximize)
x = pulp.LpVariable("x", lowBound=0)
prob += x + 5  # Objective
prob += x <= 10, "Constraint_Max"

# Solve with Optyma
result = optyma.solve(prob)

print(f"Status: {result.status}")
print(f"Objective: {result.obj_value}")
print(f"Solve time: {result.solve_time}s")
```

## Current Status

- ✅ PuLP adapter (fully functional)
- 🚧 Pyomo adapter (in development)
- 🚧 OR-Tools adapter (in development)
- ✅ Auto-debugging for infeasible models
- ✅ Static linting tools

## Development

```bash
# Clone the repository
git clone https://github.com/yourusername/optyma.git
cd optyma

# Install in development mode with dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run linting
ruff check src/
black --check src/
```

## License

MIT License - see LICENSE file for details.

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

