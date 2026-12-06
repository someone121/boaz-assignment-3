"""Guard: the frozen class contract must never change (FR-016, CLAUDE.md "FROZEN").

The hashes are of the files as committed in the project scaffold. ``.gitattributes`` forces LF
line endings, so they are the same on Windows and Linux checkouts. If this test fails, someone
edited ``contracts/``: revert the change instead of updating the hash.
"""

import hashlib
from pathlib import Path

import pytest

PINNED_SHA256 = {
    "elevator-contract.schema.json": (
        "c006682be2f72794d3ec0412a3d0d265c5b8056fd3ae30a7cdc609fb5db4922a"
    ),
    "example.config.json": "8d79bf96fc3b970a92a32c4a1a75b7c67f8fc983cdff050a42637040f0290e0e",
}


@pytest.mark.parametrize("name", sorted(PINNED_SHA256))
def test_contract_file_is_unchanged(repo_root: Path, name: str) -> None:
    content = (repo_root / "contracts" / name).read_bytes()
    assert hashlib.sha256(content).hexdigest() == PINNED_SHA256[name], (
        f"contracts/{name} changed; the class contract is frozen - revert the edit"
    )
