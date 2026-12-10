import importlib
import tomllib
from pathlib import Path

import calabi_client

PYTHON = Path(__file__).resolve().parents[1]


def test_version_matches_the_project() -> None:
    project = tomllib.loads((PYTHON / "pyproject.toml").read_text())["project"]
    assert calabi_client.__version__ == project["version"]


def test_exports_resolve() -> None:
    for name in (
        "calabi_client",
        "calabi_client.tx",
        "calabi_client.types",
        "calabi_client.ws",
        "calabi_client.invite",
    ):
        module = importlib.import_module(name)
        for export in module.__all__:
            assert hasattr(module, export), f"{name}.{export}"


def test_typed_marker_is_shipped() -> None:
    assert (PYTHON / "src/calabi_client/py.typed").is_file()
