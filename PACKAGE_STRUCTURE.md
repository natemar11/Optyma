# Optyma Package Structure

This document describes the recommended structure for the Optyma PyPI package.

## Current Structure

```
optyma/
├── LICENSE                    # MIT License
├── README.md                  # Package documentation
├── CONTRIBUTING.md            # Contribution guidelines
├── pyproject.toml             # Modern Python package configuration
├── MANIFEST.in                # Files to include in distribution
├── .gitignore                 # Git ignore patterns
├── requirements.txt           # Runtime dependencies
├── requirements-dev.txt       # Development dependencies
│
├── src/                       # Source code (src-layout)
│   └── optyma/                # Main package
│       ├── __init__.py        # Package initialization & main API
│       ├── adapters/          # Optimization library adapters
│       │   ├── __init__.py
│       │   ├── pulp_adapter.py
│       │   ├── pyomo_adapter.py
│       │   └── ortools_adapter.py
│       ├── cli/               # Command-line interface
│       │   ├── __init__.py
│       │   └── main.py
│       ├── core/              # Core types and base classes
│       │   ├── __init__.py
│       │   ├── base.py        # AbstractAdapter
│       │   └── types.py       # OptymaResult, SolverStatus, etc.
│       ├── debug/             # Debugging tools
│       │   ├── __init__.py
│       │   ├── hunter.py      # ConflictHunter
│       │   └── heuristics.py
│       └── lint/              # Linting tools
│           ├── __init__.py
│           ├── linter.py
│           └── static_checks.py
│
└── tests/                     # Test suite
    ├── __init__.py
    ├── test_solve.py          # Tests for main solve function
    └── test_debugger.py       # Tests for conflict detection
```

## Key Features of This Structure

### 1. **src-layout**
- Uses `src/` directory to prevent import conflicts during development
- Package code is isolated from test code
- Follows PEP 517/518 best practices

### 2. **Modern Build Configuration**
- `pyproject.toml` replaces `setup.py` (modern standard)
- Uses `setuptools` as build backend
- Defines dependencies, optional dependencies, and metadata

### 3. **Proper Package Organization**
- All subdirectories have `__init__.py` files
- Clear separation of concerns (adapters, core, debug, lint)
- Public API exposed through `__init__.py` files

### 4. **Testing Structure**
- Tests in separate `tests/` directory
- Follows pytest naming conventions (`test_*.py`)
- Tests can be run independently or via pytest

### 5. **Documentation**
- `README.md` for users
- `CONTRIBUTING.md` for developers
- Inline documentation in code

## Building and Publishing

### Local Development
```bash
pip install -e ".[dev]"
```

### Build Package
```bash
python -m build
```

### Publish to PyPI
```bash
python -m twine upload dist/*
```

## Next Steps for Publishing

1. **Update metadata in `pyproject.toml`**:
   - Replace placeholder author information
   - Update repository URLs
   - Set appropriate version number

2. **Create GitHub repository** (if not already done)

3. **Set up CI/CD** (optional but recommended):
   - GitHub Actions for testing
   - Automated PyPI publishing on tags

4. **Create PyPI account** and configure API tokens

5. **Test on TestPyPI first**:
   ```bash
   python -m twine upload --repository testpypi dist/*
   ```

## Version Management

Follow [Semantic Versioning](https://semver.org/):
- **MAJOR**: Breaking changes
- **MINOR**: New features (backward compatible)
- **PATCH**: Bug fixes

Update version in `pyproject.toml` before each release.

