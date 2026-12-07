import json
from pathlib import Path
from typing import Any

#: The test data every client of this repository runs against. The vectors
#: were produced by the chain's own implementation: never edit one to make a
#: test pass.
TESTDATA = Path(__file__).resolve().parents[2] / "testdata"


def fixture_bytes(name: str) -> bytes:
    return (TESTDATA / "fixtures" / f"{name}.json").read_bytes()


def fixture(name: str) -> Any:
    return json.loads(fixture_bytes(name))


def vectors(name: str) -> Any:
    return json.loads((TESTDATA / "vectors" / name).read_text())
