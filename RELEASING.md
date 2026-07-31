# Releasing python-kicad

Releases are built in GitHub Actions and uploaded with PyPI Trusted Publishing.
No PyPI API token is stored in GitHub.

## One-time publisher setup

Configure pending trusted publishers for the `python-kicad` project on both
PyPI and TestPyPI with:

- Owner: `esophagoose`
- Repository: `python-kicad`
- Workflow: `publish.yml`
- PyPI environment: `pypi`
- TestPyPI environment: `testpypi`

Create matching protected GitHub environments named `pypi` and `testpypi`.
Require reviewer approval for the production `pypi` environment.

## Validate a candidate

1. Create and activate a clean virtual environment, then install the project
   with its development dependencies:

   ```console
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install --upgrade pip
   python -m pip install -e ".[dev]"
   ```

   The development extra includes `pytest-cov`, which provides the coverage
   options configured in `pyproject.toml`.

2. Update the version in `pyproject.toml` and add its changelog entry.
3. Run the complete test suite:

   ```console
   python -m pytest
   ```

4. Build and inspect both distributions:

   ```console
   python -m build
   python -m twine check dist/*
   python scripts/check_distribution.py dist/*
   ```

5. Commit the release changes and wait for CI to pass.
6. Run the `Publish distributions` workflow manually. Manual runs publish to
   TestPyPI only.
7. Install the candidate in a clean environment, resolving dependencies from
   PyPI:

   ```console
   python -m pip install \
     --index-url https://test.pypi.org/simple/ \
     --extra-index-url https://pypi.org/simple/ \
     python-kicad==0.5.0
   ```

8. From outside the source checkout, import `pykicad` and parse a representative
   schematic and board.

## Publish to PyPI

1. Create and push an annotated tag matching the project version:

   ```console
   git tag -a v0.5.0 -m "python-kicad 0.5.0"
   git push origin v0.5.0
   ```

2. Create a GitHub Release from that tag and paste the matching changelog
   section into the release notes.
3. Publishing the release triggers `publish.yml`. The workflow verifies that
   the tag matches `pyproject.toml`, rebuilds and audits the distributions, and
   publishes them to PyPI through the protected `pypi` environment.
4. Verify the project page and install `python-kicad==0.5.0` into a fresh
   environment from PyPI.

Published filenames and versions are immutable. Corrections require a new
version.
