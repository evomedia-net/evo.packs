"""A pack says what it is, when it was downloaded, and what date its rules
are current as of - and each document keeps its own date (Kelly, 2026-12-05).

v0.0.0.1.1 stamped all 47 packs captured_at 2026-09-16, though only the CFR
packs were current as of that day: EPA, NFPA and the OSHA guidance were
downloaded on 08-31 and the directives on 09-11. The catalog's description
was empty for every content pack, and a letter of interpretation's own date
was dropped by the build.
"""
from __future__ import annotations

import argparse
import csv
import json
import tarfile

import pytest
import zstandard

from evopacks import cli
from evopacks.build import catalog, pack


def _corpus(root, corpus, rows):
    """A RAG_DOCS root with one corpus: rows are (relative_path, manifest fields)."""
    (root / corpus).mkdir(parents=True)
    fields = sorted({"relative_path", *{k for _, m in rows for k in m}})
    with open(root / corpus / "manifest.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for rel, m in rows:
            w.writerow({"relative_path": rel, **m})
    with open(root / "_TEXT_DEDUPE.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["text_path", "corpus", "embed", "chars", "source_format"])
        w.writeheader()
        for rel, _ in rows:
            tp = f"_TEXT/{corpus}/{rel.rsplit('.', 1)[0]}.txt"
            (root / tp).parent.mkdir(parents=True, exist_ok=True)
            (root / tp).write_text("text", encoding="utf-8")
            w.writerow({"text_path": tp, "corpus": corpus, "embed": "yes", "chars": 4,
                        "source_format": "." + rel.rsplit(".", 1)[1]})


def _manifest(art):
    with open(art, "rb") as raw, zstandard.ZstdDecompressor().stream_reader(raw) as z, \
            tarfile.open(fileobj=z, mode="r|") as tar:
        for m in tar:
            if m.name == "manifest.json":
                return json.loads(tar.extractfile(m).read())


SPEC = {"pack_id": "osha", "publisher": "OSHA", "rights_tier": "public-domain"}


def test_a_letter_keeps_its_own_date_and_the_pack_says_what_it_holds(tmp_path):
    root = tmp_path / "docs"
    _corpus(root, "OSHA-Interpretations", [
        ("1994/a.html", {"date": "1994-03-02", "title": "Letter A",
                         "source_url": "https://www.osha.gov/laws-regs/a"})])
    out = pack.build_content("osha-interpretations", SPEC, root, tmp_path / "dist",
                             "2026.12.05", "2026-08-31", "OSHA-Interpretations")
    m = _manifest(tmp_path / "dist" / out["artifact"])
    assert m["files"][0]["date"] == "1994-03-02"
    assert m["files"][0]["source_url"] == "https://www.osha.gov/laws-regs/a"
    assert m["captured_at"] == "2026-08-31"
    assert m["effective_as_of"] == "", "guidance has no legal as-of date"
    assert "letters of interpretation" in m["description"]


def test_a_cfr_pack_is_current_as_of_ecfrs_issue_date(tmp_path):
    root = tmp_path / "docs"
    _corpus(root, "CFR-49", [
        ("171/171.10.txt", {"issue_date": "2026-09-16", "source_url": "https://www.ecfr.gov/x"}),
        ("172/172.101.txt", {"issue_date": "2026-09-16", "source_url": "https://www.ecfr.gov/y"})])
    spec = {"pack_id": "dot-hazmat", "publisher": "GPO / eCFR", "rights_tier": "public-domain",
            "summary": "The Hazardous Materials Regulations."}
    out = pack.build_content("dot-hazmat", spec, root, tmp_path / "dist",
                             "2026.12.05", "2026-09-18", "CFR-49")
    m = _manifest(tmp_path / "dist" / out["artifact"])
    assert (m["captured_at"], m["effective_as_of"]) == ("2026-09-18", "2026-09-16")
    assert m["description"] == "The Hazardous Materials Regulations."
    assert all("issue_date" not in f for f in m["files"]), "carried as `date`, not twice"
    assert {f["date"] for f in m["files"]} == {"2026-09-16"}

    cat = catalog.build(dist=tmp_path / "dist", out=tmp_path / "packs.json",
                        release_base="https://github.com/evomedia-net/evo.packs/releases/download/v9")
    entry = json.loads((tmp_path / "packs.json").read_text())["packs"][0]
    assert cat["packs"] == 1
    assert entry["description"] == "The Hazardous Materials Regulations."
    assert entry["effective_as_of"] == "2026-09-16"
    assert entry["url"].endswith("/v9/dot-hazmat-2026.12.05.tar.zst"), "the direct download link"


def test_an_epa_section_is_described_from_its_topic():
    d = pack.describe("epa-oil-spills", {"pack_id": "epa"}, "EPA - Oil Spills",
                      "U.S. Environmental Protection Agency", 120, "oil-spills")
    assert "120" in d and "Oil" in d


def test_every_pack_has_a_description():
    for pid in pack.MEMBER_DESCRIPTIONS:
        assert pack.describe(pid, {}, pid, "OSHA", 1, None)
    assert pack.describe("x", {"pack_id": "y"}, "X", "P", 3, None) == "X: 3 documents from P."


def test_one_capture_date_for_every_corpus_is_refused():
    with pytest.raises(SystemExit, match="--only"):
        cli.cmd_build(argparse.Namespace(dist="dist", only=None, version=None,
                                         captured="2026-09-16"))


def test_every_spec_has_a_summary_a_reader_can_use():
    import pathlib
    for f in (pathlib.Path(__file__).resolve().parents[1] / "pack-specs").glob("*.json"):
        assert json.loads(f.read_text(encoding="utf-8")).get("summary"), f.name
