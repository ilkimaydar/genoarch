"""Shared helpers of the tests (a module, not a conftest, so tests can import names from it)."""

import hashlib
import hmac
import json
from pathlib import Path

from genoarch_resources import Register

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent
SB1 = HERE / "fixtures" / "spec_copies" / "SB1"
S02 = HERE / "fixtures" / "spec_copies" / "S02"
IMP22_EXAMPLES = PACKAGE.parent / "genoarch_variants" / "examples"
PACKAGE_SOURCE = PACKAGE / "genoarch_variants_ext"
REGISTER_HEADER = (
    "dataset_id\tname\tkind\tseries\trelease_or_version\trelease_date\tlicence\tlicence_class\tcost\t"
    "commercial_use\tstatus\tverified_on\tverified_by\tgenome_build\tpins\n"
)
SIBLINGS = (
    "genoarch_variants",
    "genoarch_schema",
    "genoarch_prov",
    "genoarch_resources",
    "genoarch_interop",
    "genoarch_gov",
    "genoarch_privacy",
    "genoarch_report",
    "genoarch_qa",
    "genoarch_dossier",
)


def sys_path_lines() -> str:
    """Python lines that put this package and its siblings on `sys.path` (for a test that starts a fresh interpreter)."""
    return f"import sys\nsys.path[:0] = {[str(PACKAGE)] + [str(PACKAGE.parent / n) for n in SIBLINGS]!r}\n"


def sb1_text(relative: str) -> str:
    return (SB1 / relative).read_text(encoding="utf-8")


def sb1_json(relative: str):
    return json.loads(sb1_text(relative))


def register_for(
    folder: Path, exons_text: str, *, build: str = "GRCh38", status: str = "VERIFIED_OPEN", resource_id: str = "SYN-E01", filename: str = "exons.tsv"
):
    """Write the exon table and a one-row register that pins it, and return the loaded register."""
    data = exons_text.encode("utf-8")
    (folder / filename).write_bytes(data)
    row = (
        f"{resource_id}\tSYNTHETIC exon table\tdata\tsyn-exons\tsyn-0\t2026-12-25\tSYNTHETIC test asset\t"
        f"OPEN_CC0\tFREE\tYES\t{status}\t2026-12-25\tSYNTHETIC\t{build}\t"
        f"{filename}|{hashlib.sha256(data).hexdigest()}|{len(data)}\n"
    )
    (folder / "register.tsv").write_text(REGISTER_HEADER + row, encoding="utf-8")
    return Register.from_files([folder / "register.tsv"])


class StandInCipher:
    """A test double with the shape of an authenticated cipher. It is NOT a cipher: a keystream from HMAC-SHA256 xor-ed over the bytes. Tests only."""

    name = "STAND-IN-FOR-TESTS-NOT-A-CIPHER"

    def _stream(self, key: bytes, size: int, associated: bytes) -> bytes:
        out = b""
        counter = 0
        while len(out) < size:
            out += hmac.new(key, associated + counter.to_bytes(4, "big"), hashlib.sha256).digest()
            counter += 1
        return out[:size]

    def encrypt(self, key: bytes, plaintext: bytes, associated: bytes) -> bytes:
        return bytes(a ^ b for a, b in zip(plaintext, self._stream(key, len(plaintext), associated)))

    def decrypt(self, key: bytes, ciphertext: bytes, associated: bytes) -> bytes:
        return self.encrypt(key, ciphertext, associated)
