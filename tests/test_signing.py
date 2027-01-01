"""packs.json is signed, and a sealed deployment can check it (evo.ai#242).

A pack folder carried to a deployment with no network holds the catalog and
the artifacts together, so the checksums in the catalog prove the artifacts
match it - and nothing more. The signature is what proves the catalog came
from this pipeline.

The known-answer test at the bottom pins the FORMAT. evo-ai's verifier
carries the same vector, so a change on either side that would make a real
release unverifiable fails a test in both repos, not an install on a box
nobody can reach.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, mldsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from evopacks.build import sign


@pytest.fixture(params=sign.KEY_TYPES)
def key(request, tmp_path):
    return sign.keygen(tmp_path / "keys" / "evopacks-signing.pem", request.param)


def _type(key: dict) -> str:
    return "mldsa65" if key["public_key"].startswith("mldsa65:") else "ed25519"


@pytest.fixture
def folder(tmp_path, key):
    """A release as it would be carried across: catalog, signature, artifacts."""
    d = tmp_path / "release"
    d.mkdir()
    arts = {"cfr-29": b"cfr-29 artifact bytes", "dot-hazmat": b"dot-hazmat artifact bytes"}
    for pid, data in arts.items():
        (d / f"{pid}.tar.zst").write_bytes(data)
    catalog = {"schema": 1, "packs": [
        {"pack_id": pid, "artifact": f"{pid}.tar.zst",
         "artifact_sha256": hashlib.sha256(data).hexdigest()} for pid, data in arts.items()]}
    (d / "packs.json").write_text(json.dumps(catalog, indent=1) + "\n", encoding="utf-8")
    sign.sign(d / "packs.json", Path(key["private_key"]))
    return d


# ── sign and verify ──────────────────────────────────────────────────────

def test_a_signed_folder_verifies(folder, key):
    out = sign.verify_folder(folder, key["public_key"])
    assert out == {"signature": "valid", "verified": ["cfr-29", "dot-hazmat"],
                   "mismatched": [], "absent": []}


def test_a_catalog_changed_after_signing_fails(folder, key):
    """The case the signature exists for: someone edits a checksum to match a
    swapped artifact. The checksum check alone would pass it."""
    p = folder / "packs.json"
    p.write_text(p.read_text(encoding="utf-8").replace("cfr-29", "cfr-30"), encoding="utf-8")
    with pytest.raises(sign.SignatureError, match="changed after it was signed"):
        sign.verify_folder(folder, key["public_key"])


def test_a_different_key_fails(folder, key, tmp_path):
    other = sign.keygen(tmp_path / "other" / "k.pem", _type(key))
    with pytest.raises(sign.SignatureError, match="signed by a different key"):
        sign.verify_folder(folder, other["public_key"])


def test_no_signature_fails(folder, key):
    (folder / sign.signature_name(key["public_key"])).unlink()
    with pytest.raises(sign.SignatureError, match="not signed"):
        sign.verify_folder(folder, key["public_key"])


@pytest.mark.parametrize("garbled", ["not-a-key", "mldsa65:not-a-key", "mldsa65:AAAA"])
def test_a_garbled_public_key_says_so(folder, garbled):
    with pytest.raises(sign.SignatureError, match="the public key is neither"):
        sign.verify_folder(folder, garbled)


def test_a_swapped_artifact_is_reported(folder, key):
    (folder / "dot-hazmat.tar.zst").write_bytes(b"something else")
    out = sign.verify_folder(folder, key["public_key"])
    assert out["mismatched"] == ["dot-hazmat"] and out["verified"] == ["cfr-29"]


def test_a_subset_folder_reports_what_is_absent(folder, key):
    """Carrying only the packs a site wants is fine; it is reported, not failed."""
    (folder / "cfr-29.tar.zst").unlink()
    out = sign.verify_folder(folder, key["public_key"])
    assert out["absent"] == ["cfr-29"] and out["verified"] == ["dot-hazmat"]


# ── two key types, side by side ──────────────────────────────────────────

def test_a_new_key_is_post_quantum_unless_asked_otherwise(tmp_path):
    assert _type(sign.keygen(tmp_path / "k.pem")) == "mldsa65"


def test_a_release_signed_with_both_keys_verifies_with_either(folder, tmp_path):
    keys = [sign.keygen(tmp_path / t / "k.pem", t) for t in sign.KEY_TYPES]
    r = _cli("sign", "--catalog", str(folder / "packs.json"),
             "--key", keys[0]["private_key"], "--key", keys[1]["private_key"])
    assert r.returncode == 0, r.stderr
    for k in keys:
        assert sign.verify_folder(folder, k["public_key"])["signature"] == "valid"


def test_a_post_quantum_key_never_falls_back_to_the_ed25519_signature(folder, tmp_path):
    """With only the older signature there, the folder is unsigned as far as
    a deployment that pins the new key is concerned."""
    for f in folder.glob("packs.json.*"):
        f.unlink()
    old = sign.keygen(tmp_path / "old" / "k.pem", "ed25519")
    sign.sign(folder / "packs.json", Path(old["private_key"]))
    new = sign.keygen(tmp_path / "new" / "k.pem", "mldsa65")
    with pytest.raises(sign.SignatureError, match="no packs.json.mldsa65.sig beside it"):
        sign.verify_folder(folder, new["public_key"])


def test_signing_with_another_kind_of_key_says_so(folder, tmp_path):
    pem = ec.generate_private_key(ec.SECP256R1()).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption())
    (tmp_path / "ec.pem").write_bytes(pem)
    r = _cli("sign", "--catalog", str(folder / "packs.json"), "--key", str(tmp_path / "ec.pem"))
    assert r.returncode != 0 and "not an ML-DSA-65 or Ed25519 private key" in r.stderr


# ── the key is hard to lose and hard to leak ─────────────────────────────

def test_keygen_will_not_overwrite_a_key(key):
    with pytest.raises(sign.SignatureError, match="orphan every deployment"):
        sign.keygen(Path(key["private_key"]))


def test_keygen_refuses_a_path_inside_a_repository(tmp_path):
    repo = tmp_path / "some-repo"
    (repo / ".git").mkdir(parents=True)
    with pytest.raises(sign.SignatureError, match="inside the git working tree"):
        sign.keygen(repo / "keys" / "k.pem")
    assert not (repo / "keys" / "k.pem").exists()


# ── the CLI exits non-zero on anything an operator must not carry in ─────

def _cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "evopacks.cli", *args],
                          capture_output=True, text=True,
                          cwd=Path(__file__).resolve().parents[1])


def test_cli_verify_passes_a_good_folder(folder, key):
    r = _cli("verify", str(folder), "--public-key", key["public_key"])
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["signature"] == "valid"


def test_cli_verify_fails_a_swapped_artifact(folder, key):
    (folder / "cfr-29.tar.zst").write_bytes(b"swapped")
    r = _cli("verify", str(folder), "--public-key", key["public_key"])
    assert r.returncode != 0 and "do not match packs.json" in r.stderr


def test_cli_verify_fails_a_bad_signature(folder, key, tmp_path):
    other = sign.keygen(tmp_path / "o" / "k.pem", _type(key))
    r = _cli("verify", str(folder), "--public-key", other["public_key"])
    assert r.returncode != 0 and "does not match its signature" in r.stderr


# ── the format, pinned: evo-ai's tests carry the same vector ─────────────

_SEED = bytes(range(32))
_CATALOG = b'{"schema": 1, "packs": []}\n'
_PUBLIC = "A6EHv/POEL4dcN0Y50vAmWfk1jCbpQ1fHdyGZBJVMbg="
_SIGNATURE = ("Z78fVD2Z/ocWGFLj/ivI39EQEH5Pd94xXEXKiGQ0ojZ7Eoy/BAOnMCf372Ppkm822J1wnB/"
              "L2/kX2QKhygsTBA==")


def test_known_answer_signature():
    private = Ed25519PrivateKey.from_private_bytes(_SEED)
    assert sign.public_key_text(private) == _PUBLIC
    assert sign.sign_bytes(private, _CATALOG) == _SIGNATURE
    sign.verify_bytes(_CATALOG, _SIGNATURE, _PUBLIC)

#: The ML-DSA-65 vector, from the same seed over the same catalog. Kept in
#: files because the key and the signature are kilobytes long, with their
#: digests here: the other repo's test names the same two digests.
_VECTORS = Path(__file__).parent / "vectors"
_MLDSA65_SHA256 = {
    "mldsa65.pub": "8458878c763e1d865eb9cfba423781b3d079d7153f090ab8cc3474ce216ad1f9",
    "mldsa65.sig": "a406f86030abd4c4882c7cbad51abd81eade0c260b3804b637b90d07c33c9cb4",
}


def _vector(name: str) -> bytes:
    data = (_VECTORS / name).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(data).hexdigest() == _MLDSA65_SHA256[name]
    return data.strip()


def test_known_answer_mldsa65_signature():
    """ML-DSA signatures are randomized, so the vector pins what verifies."""
    public, signature = (_vector(n).decode("ascii") for n in _MLDSA65_SHA256)
    private = mldsa.MLDSA65PrivateKey.from_seed_bytes(_SEED)
    assert sign.public_key_text(private) == public
    sign.verify_bytes(_CATALOG, signature, public)
    sign.verify_bytes(_CATALOG, sign.sign_bytes(private, _CATALOG), public)
    with pytest.raises(sign.SignatureError):
        sign.verify_bytes(_CATALOG + b" ", signature, public)
