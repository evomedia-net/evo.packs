"""The Hazardous Materials Table is filed one entry per file, and a later
packing group keeps its columns (Ask AI benchmark, 2026-12-05: "black carbon"
never reached the carbon row, one sixth of a passage of repeated labels)."""
from evopacks.collect import ecfr

HEAD = """<THEAD><TR>
<TH>(1)<br></br>Symbols</TH>
<TH>(2)<br></br>Hazardous materials descriptions and proper shipping names</TH>
<TH>(3)<br></br>Hazard class or Division</TH>
<TH>(4)<br></br>Identification Numbers</TH>
<TH>(5)<br></br>PG</TH>
<TH>(6)<br></br>Label Codes</TH>
</TR></THEAD>"""


def _table(body: str) -> str:
    return f"<TABLE>{HEAD}<TBODY>{body}</TBODY></TABLE>"


def _lines(xml: str) -> list[str]:
    return [l for l in ecfr.to_text(xml).split("\n") if l.strip()]


def test_a_rowspan_cell_is_carried_into_the_rows_below():
    rows = _lines(_table(
        "<TR><TD>I</TD><TD rowspan=\"2\">Carbon, animal or vegetable origin</TD>"
        "<TD rowspan=\"2\">4.2</TD><TD rowspan=\"2\">UN1361</TD><TD>II</TD><TD>4.2</TD></TR>"
        "<TR><TD></TD><TD>III</TD><TD>4.2</TD></TR>"))
    assert len(rows) == 2
    assert "proper shipping names: Carbon, animal or vegetable origin" in rows[1]
    assert "Identification Numbers: UN1361" in rows[1]
    assert "PG: III" in rows[1] and "Label Codes: 4.2" in rows[1]


def test_a_short_row_loses_its_left_cells_not_its_right():
    """eCFR without rowspan: the shared cells are simply absent."""
    rows = _lines(_table(
        "<TR><TD></TD><TD>Carbon, activated</TD><TD>4.2</TD><TD>UN1362</TD><TD>III</TD><TD>4.2</TD></TR>"
        "<TR><TD>II</TD><TD>4.2</TD></TR>"))
    assert rows[1] == "PG: II | Label Codes: 4.2"


def test_a_colspan_cell_fills_its_columns():
    rows = _lines(_table("<TR><TD colspan=\"4\">Note row</TD><TD>II</TD><TD>8</TD></TR>"))
    assert rows == ["Symbols: Note row | PG: II | Label Codes: 8"]


BODY = "\n".join([
    "§ 172.101 Purpose and use of the hazardous materials table.",
    "(a) The Table designates the materials listed therein.",
    "Hazardous materials descriptions and proper shipping names: Carbolic acid, see Phenol, solid",
    "Symbols: I | Hazardous materials descriptions and proper shipping names: Carbon, activated | Hazard class or Division: 4.2 | Identification Numbers: UN1362 | PG: III | Label Codes: 4.2",
    "Symbols: I | Hazardous materials descriptions and proper shipping names: Carbon, animal or vegetable origin | Hazard class or Division: 4.2 | Identification Numbers: UN1361 | PG: II | Label Codes: 4.2",
    "PG: III | Label Codes: 4.2",
    "Hazardous materials descriptions and proper shipping names: Nitroglycerin, liquid, not desensitized | Hazard class or Division: Forbidden",
    "Appendix A to § 172.101",
    "Hazardous substance: Nitroglycerine | Reportable quantity (RQ) pounds (kilograms): 10 (4.54)",
])


def test_each_material_is_its_own_entry():
    prose, entries, refs = ecfr.split_hmt(BODY)
    names = [n for n, _ in entries]
    assert names == ["Carbon, activated", "Carbon, animal or vegetable origin",
                     "Nitroglycerin, liquid, not desensitized"]
    carbon = dict(entries)["Carbon, animal or vegetable origin"]
    assert len(carbon) == 2 and carbon[1] == "PG: III | Label Codes: 4.2"
    assert refs == [BODY.split("\n")[2]]


def test_the_prose_keeps_everything_but_the_rows():
    prose, _, _ = ecfr.split_hmt(BODY)
    assert "(a) The Table designates" in prose
    assert "Appendix A to § 172.101" in prose
    assert "Hazardous substance: Nitroglycerine" in prose, "Appendix A is not the HMT"
    assert "UN1361" not in prose
    assert "172.101-table/" in prose, "a reader of the section learns where the rows went"


def test_a_packing_group_in_the_name_column_joins_the_entry_above():
    body = BODY.replace("PG: III | Label Codes: 4.2",
                        "Hazardous materials descriptions and proper shipping names: III | Hazard class or Division: 4.2")
    _, entries, _ = ecfr.split_hmt(body)
    assert "III" not in [n for n, _ in entries]
    assert len(dict(entries)["Carbon, animal or vegetable origin"]) == 2


def test_entry_files_lead_with_the_material_name():
    _, entries, refs = ecfr.split_hmt(BODY)
    files = ecfr.hmt_files(entries, refs, 49, "172.101")
    rel, subj, text = next(f for f in files if "animal" in f[0])
    assert rel == "172.101-table/Carbon-animal-or-vegetable-origin.txt"
    assert subj == "Hazardous Materials Table - Carbon, animal or vegetable origin"
    assert text.startswith("Carbon, animal or vegetable origin: the Hazardous Materials Table entry, 49 CFR 172.101.")
    assert files[-1][0] == "172.101-table/cross-references.txt"
    assert "Carbolic acid, see Phenol" in files[-1][2]


def test_a_repeated_name_gets_its_own_file():
    entries = [("Ammunition, smoke", ["a"]), ("Other", ["b"]), ("Ammunition, smoke", ["c"])]
    rels = [f[0] for f in ecfr.hmt_files(entries, [], 49, "172.101")]
    assert rels == ["172.101-table/Ammunition-smoke.txt", "172.101-table/Other.txt",
                    "172.101-table/Ammunition-smoke-2.txt"]


def test_collect_writes_the_entries_beside_the_section(tmp_path, monkeypatch):
    xml = ('<DIV8 N="172.101" TYPE="SECTION"><HEAD>&#167; 172.101 Purpose and use of the '
           'hazardous materials table.</HEAD><P>(a) The Table designates the materials.</P>'
           + _table("<TR><TD>I</TD><TD rowspan=\"2\">Carbon, animal or vegetable origin</TD>"
                    "<TD rowspan=\"2\">4.2</TD><TD rowspan=\"2\">UN1361</TD><TD>II</TD><TD>4.2</TD></TR>"
                    "<TR><TD></TD><TD>III</TD><TD>4.2</TD></TR>") + "</DIV8>")

    def get(url, **kw):
        if url.endswith("titles.json"):
            return '{"titles": [{"number": 49, "up_to_date_as_of": "2026-12-01"}]}'
        return xml if "part=172" in url else None

    monkeypatch.setattr(ecfr.http, "get", get)
    ecfr.collect(49, tmp_path)
    sect = tmp_path / "CFR-49" / "Sections"
    entry = (sect / "172.101-table" / "Carbon-animal-or-vegetable-origin.txt").read_text(encoding="utf-8")
    assert "Subject: Hazardous Materials Table - Carbon, animal or vegetable origin" in entry
    assert "Source: https://www.ecfr.gov/current/title-49/part-172/section-172.101" in entry
    assert entry.count("UN1361") == 2, "both packing groups, each with its UN number"
    section = next(sect.glob("172.101__*.txt")).read_text(encoding="utf-8")
    assert "UN1361" not in section and "(a) The Table designates" in section
    manifest = (tmp_path / "CFR-49" / "manifest.csv").read_text(encoding="utf-8-sig")
    assert "Sections/172.101-table/Carbon-animal-or-vegetable-origin.txt" in manifest
