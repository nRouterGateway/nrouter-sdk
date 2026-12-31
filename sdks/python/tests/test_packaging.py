"""The manifest is load-bearing and has broken before.

- The distribution name (`nrouter-sdk`) differs from the import package
  (`nroutersdk`), so `[tool.hatch.build.targets.wheel] packages` is REQUIRED —
  without it the wheel builds with no package in it at all.
- The package metadata and development tools must agree on the Python minimum.
"""

from __future__ import annotations

import pathlib
import tomllib

MANIFEST = pathlib.Path(__file__).resolve().parent.parent / "pyproject.toml"


def manifest() -> dict:
    return tomllib.loads(MANIFEST.read_text())


def test_the_wheel_names_the_import_package_explicitly():
    assert manifest()["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"] == ["nroutersdk"]


def test_python_minimum_matches_the_tooling():
    config = manifest()
    assert config["project"]["requires-python"] == ">=3.12"
    assert config["tool"]["mypy"]["python_version"] == "3.12"
    assert config["tool"]["ruff"]["target-version"] == "py312"


def test_no_classifier_promises_an_unsupported_interpreter():
    classifiers = manifest()["project"]["classifiers"]
    prefix = "Programming Language :: Python :: 3."
    assert min(int(c.removeprefix(prefix)) for c in classifiers if c.startswith(prefix)) == 12


def test_every_dependency_is_bounded_above():
    """An unbounded floor is how this client ended up running against an
    untested openai major."""
    for spec in manifest()["project"]["dependencies"]:
        assert "<" in spec, f"{spec} has no upper bound"


def test_the_version_matches_the_package():
    from nroutersdk import __version__

    assert manifest()["project"]["version"] == __version__
