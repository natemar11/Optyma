# Contributing to Optyma

Thank you for your interest in contributing to Optyma!

## Development Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/yourusername/optyma.git
   cd optyma
   ```

2. **Create a virtual environment**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install in development mode**
   ```bash
   pip install -e ".[dev]"
   ```

## Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=optyma --cov-report=html

# Run specific test file
pytest tests/test_solve.py
```

## Code Style

We use:
- **Black** for code formatting
- **Ruff** for linting
- **mypy** for type checking (optional)

```bash
# Format code
black src/ tests/

# Check linting
ruff check src/ tests/

# Type checking
mypy src/
```

## Building the Package

```bash
# Build source distribution
python -m build

# Build wheel
python -m build --wheel
```

## Publishing to PyPI (for maintainers)

1. **Update version** in `pyproject.toml`
2. **Build the package**
   ```bash
   python -m build
   ```
3. **Test upload to TestPyPI**
   ```bash
   python -m twine upload --repository testpypi dist/*
   ```
4. **Upload to PyPI**
   ```bash
   python -m twine upload dist/*
   ```

## Pull Request Process

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Make your changes
4. Add tests for new functionality
5. Ensure all tests pass (`pytest`)
6. Run linting (`ruff check src/ tests/`)
7. Commit your changes (`git commit -m 'Add amazing feature'`)
8. Push to the branch (`git push origin feature/amazing-feature`)
9. Open a Pull Request

