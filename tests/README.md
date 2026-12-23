# PyKiCad Tests

This directory contains comprehensive unit tests for the PyKiCad library.

## Test Structure

- `test_declarative_parser.py` - Tests for the declarative KiCad parser entry points
- `test_sexp.py` - Tests for generic S-expression parsing and serialization
- `test_models.py` - Tests for the Pydantic data models
- `test_integration.py` - Integration tests for the full parsing pipeline
- `test_design_rules.py` - Custom design rule (`.kicad_dru`) parsing, byte-exact writes, and source-preserving edits
- `test_bom.py`, `test_export_jlcpcb_script.py`, `test_pcb_scripts.py`, `test_svg.py` - Feature-level behavior checks

## Running Tests

### Prerequisites

Install the development dependencies:

```bash
pip install -e ".[dev]"
```

### Run All Tests

```bash
pytest
```

### Run Tests with Coverage

```bash
pytest --cov=. --cov-report=html
```

This will generate an HTML coverage report in `htmlcov/index.html`.

### Run Specific Test Files

```bash
# Run only declarative parser tests
pytest tests/test_declarative_parser.py

# Run only model tests
pytest tests/test_models.py

# Run only integration tests
pytest tests/test_integration.py
```

### Run Specific Test Classes

```bash
# Run only the SVG export tests
pytest tests/test_svg.py::TestPcbSvgExport

# Run only TestSchematic class
pytest tests/test_models.py::TestSchematic
```

### Run Specific Test Methods

```bash
# Run a specific test method
pytest tests/test_declarative_parser.py::test_declarative_parser_reads_sample_board_fixture
```

### Run Tests with Verbose Output

```bash
pytest -v
```

### Run Tests with Detailed Output

```bash
pytest -vv
```

### Run Tests and Stop on First Failure

```bash
pytest -x
```

### Run Tests and Show Local Variables on Failure

```bash
pytest -l
```

## Test Categories

### Parser Tests (`test_declarative_parser.py`, `test_sexp.py`)

Tests for the declarative parser:
- Root dispatch for PCB, schematic, and netlist documents
- Unknown-tag preservation
- Parsing of real KiCad fixtures
- Netlist-specific section handling
- Strict S-expression validation, numeric spelling preservation, and serialization

### Model Tests (`test_models.py`)

Tests for Pydantic data models:
- Basic model creation and validation
- List-to-dict conversion for BaseListModel
- Named model conversion for NamedModel
- Enum values and validation
- Nested model relationships

### Integration Tests (`test_integration.py`)

End-to-end tests using real KiCad fixtures:
- Full parsing pipeline validation
- Data consistency across different files
- Element parsing verification

### Feature Tests

Focused tests cover:
- BOM generation
- JLCPCB export helpers
- PCB filtering scripts
- SVG rendering

## Test Data

Tests use KiCad files from the `testdata/` directory, including:
- `sample.kicad_sch` - A comprehensive schematic with many elements
- `STM32F4_REV2.kicad_pcb` - A real PCB used for parser and integration checks

## Coverage

The tests aim to achieve high code coverage across:
- All public functions and methods
- All data model classes and validators
- Error handling paths
- Edge cases and boundary conditions

## Continuous Integration

These tests are designed to run in CI/CD pipelines and provide:
- Fast execution for unit tests
- Comprehensive coverage reporting
- Clear failure messages
- Consistent results across environments

## Adding New Tests

When adding new functionality:

1. Add parser tests for new syntax coverage when the declarative reader changes
2. Add model tests for new data structures
3. Add integration tests for end-to-end scenarios
4. Add feature tests for scripts or exporters

Follow the existing patterns for:
- Test class and method naming
- Docstrings and comments
- Assertion patterns
- Error handling tests
