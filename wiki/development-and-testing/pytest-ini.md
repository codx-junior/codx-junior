# Development and Testing Configuration

## Overview
This project uses `pytest` as its primary testing framework. `pytest.ini` selects the test tree and the file/function naming conventions; it sets no import path (`pythonpath` is **not** defined) and keeps `addopts` free of plugin flags so the plain command works in any environment.

## Configuration Details
Tests live in `tests/` and are collected from there. The suite is runnable without any installed plugin:

```bash
python3 -m pytest -q
```

### Settings
- **Test paths**: `testpaths = tests` — a bare `pytest` never walks the documentation tree.
- **Naming**: `python_files = test_*.py`, `python_functions = test_*`.
- **Addopts**: `-q` only. Coverage flags (`--cov=…`) are **not** in `addopts`, because they are registered by the `pytest-cov` plugin and, when it is missing, every run aborts with `unrecognized arguments` (exit code 4, 0 tests collected).
- **Coverage is opt-in**: run it explicitly when `pytest-cov` is installed.

```bash
python3 -m pytest -q --cov=server --cov-report=term-missing --cov-report=xml:coverage.xml
```
- **Import path**: there is no `pythonpath` entry; the test modules add the project root to `sys.path` themselves, so `import server` resolves from the repository root.

***

**References**
- [Development and Testing] project="codx-junior" file="/pytest.ini"