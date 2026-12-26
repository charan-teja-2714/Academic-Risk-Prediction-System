"""Read-only adversarial QA & regression tests for Engineering College v0.3.1 Excel templates.

Never modifies the generated templates in templates/engineering_college/.
All adversarial mutations and reproducibility runs execute strictly inside pytest's tmp_path.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import re
import shutil
import time
import zipfile
from pathlib import Path

import defusedxml.ElementTree as DET
import openpyxl
import pandas as pd
import pytest
from openpyxl.utils.datetime import from_excel

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEMPLATES_DIR = PROJECT_ROOT / "templates" / "engineering_college"
SUBJECT_V03 = TEMPLATES_DIR / "Subject_Level_Historical_Template_v0.3.xlsx"
SEMESTER_V03 = TEMPLATES_DIR / "Semester_Level_Historical_Template_v0.3.xlsx"
SUBJECT_XLSX = TEMPLATES_DIR / "Subject_Level_Historical_Template_v0.3.1.xlsx"
SEMESTER_XLSX = TEMPLATES_DIR / "Semester_Level_Historical_Template_v0.3.1.xlsx"
SCHEMA_PATH = PROJECT_ROOT / "config" / "engineering_institution_config.schema.json"
EXAMPLE_CONFIG = PROJECT_ROOT / "config" / "engineering_institution_config.example.json"
GEN_PATH = PROJECT_ROOT / "scripts" / "generate_engineering_templates.py"

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def _iter_raw_dvs(path: Path):
    with zipfile.ZipFile(path) as z:
        wb_xml = DET.fromstring(z.read("xl/workbook.xml"))
        for idx, sh in enumerate(wb_xml.findall(".//m:sheet", NS), start=1):
            sname = sh.attrib["name"]
            wf = f"xl/worksheets/sheet{idx}.xml"
            root = DET.fromstring(z.read(wf))
            for dv in root.findall(".//m:dataValidation", NS):
                yield sname, dv


def _load_generator():
    spec = importlib.util.spec_from_file_location("gen_tpl_v031", GEN_PATH)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_v03_originals_preserved_unchanged() -> None:
    assert _sha256(SUBJECT_V03) == "A4ECFE635DE3966B2C7844C92DFC177ADDB1A60DBC71B280F36082A21E03B75A"
    assert _sha256(SEMESTER_V03) == "D9524320A1B1C6189D322F1A48068EF6D218B7E528C18719FEE8DC5A40D5730F"


@pytest.mark.parametrize(
    "path,expected_dv_count,expected_fk_count,expected_date_count,expected_xml_count,expected_filter_names",
    [
        (SUBJECT_XLSX, 84, 12, 13, 19, 8),
        (SEMESTER_XLSX, 58, 2, 4, 14, 3),
    ],
)
def test_ooxml_archive_integrity_and_d1_d2_d5_alert_config(
    path: Path,
    expected_dv_count: int,
    expected_fk_count: int,
    expected_date_count: int,
    expected_xml_count: int,
    expected_filter_names: int,
) -> None:
    assert path.is_file()
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        assert not any("externalLink" in n or "calcChain" in n or "vba" in n.lower() for n in names)
        xml_names = [n for n in names if n.endswith(".xml") or n.endswith(".rels")]
        assert len(xml_names) == expected_xml_count
        for n in xml_names:
            DET.fromstring(z.read(n))
        wb_xml = DET.fromstring(z.read("xl/workbook.xml"))
        sheets = wb_xml.findall(".//m:sheet", NS)
        assert all(len(s.attrib["name"]) <= 31 for s in sheets)
        assert sheets[-1].attrib["name"] == "_AllowedValues"
        assert sheets[-1].attrib.get("state") == "hidden"
        defined_names = wb_xml.findall(".//m:definedName", NS)
        assert len(defined_names) == expected_filter_names
        assert all(d.attrib.get("name") == "_xlnm._FilterDatabase" for d in defined_names)

    dvs = list(_iter_raw_dvs(path))
    assert len(dvs) == expected_dv_count
    # OOXML inverted semantics: showDropDown="0" shows the dropdown arrow.
    assert all(dv.attrib.get("showDropDown") == "0" for _, dv in dvs)

    fk_count = 0
    date_count = 0
    meta_count = 0
    for sname, dv in dvs:
        a = dv.attrib
        for attr, limit in (("errorTitle", 32), ("error", 225), ("promptTitle", 32), ("prompt", 225)):
            val = a.get(attr)
            if val:
                assert len(val) <= limit, f"{sname} {attr} exceeds Excel limit ({len(val)} > {limit})"

        is_fk = a.get("promptTitle") == "Cross-Sheet Reference"
        if is_fk:
            fk_count += 1
            assert a.get("showErrorMessage") == "0", (sname, a.get("sqref"))
            assert a.get("errorStyle") == "information", (sname, a.get("sqref"))
            assert a.get("showInputMessage") == "1", (sname, a.get("sqref"))
            assert a.get("prompt"), (sname, a.get("sqref"))
        else:
            assert a.get("showErrorMessage") == "1", (sname, a.get("sqref"))
            assert a.get("errorStyle") == "stop", (sname, a.get("sqref"))
            assert a.get("errorTitle"), (sname, a.get("sqref"))
            assert a.get("error"), (sname, a.get("sqref"))
            if sname == "Metadata":
                meta_count += 1

        if a.get("type") == "date":
            date_count += 1
            f1 = dv.find("m:formula1", NS)
            f2 = dv.find("m:formula2", NS)
            assert f1 is not None and f2 is not None
            assert f1.text == "32874" and f2.text == "73415", (sname, a.get("sqref"), f1.text, f2.text)
            assert from_excel(int(f1.text)).date() == dt.date(1990, 1, 1)
            assert from_excel(int(f2.text)).date() == dt.date(2100, 12, 31)

    assert fk_count == expected_fk_count
    assert date_count == expected_date_count
    assert meta_count == 4


def test_d3_max_score_at_entry_and_d5_component_code_dropdown() -> None:
    wb = openpyxl.load_workbook(SUBJECT_XLSX)
    ws = wb["Assessment_Marks"]
    dvs = {str(dv.sqref): dv for dv in ws.data_validations.dataValidation}

    # D-3: max_score_at_entry (col I) lower bound is 0.01 (> 0)
    dv_max = dvs["I2:I5001"]
    assert dv_max.type == "decimal"
    assert float(dv_max.formula1) == pytest.approx(0.01)
    assert dv_max.showErrorMessage is True
    assert dv_max.errorStyle == "stop"

    # D-5: component_code (col C) non-blocking assistive FK dropdown
    assert "C2:C5001" in dvs
    dv_comp = dvs["C2:C5001"]
    assert dv_comp.type == "list"
    assert dv_comp.formula1 == "'Assessment_Components'!$B$2:$B$5001"
    assert dv_comp.showErrorMessage is False
    assert dv_comp.errorStyle == "information"
    assert dv_comp.showInputMessage is True
    assert "(offering_code, component_code)" in (dv_comp.prompt or "")


@pytest.mark.parametrize("path", [SUBJECT_XLSX, SEMESTER_XLSX])
def test_compatibility_empty_pii_free_and_no_formulas(path: Path) -> None:
    wb = openpyxl.load_workbook(path)
    wb_ro = openpyxl.load_workbook(path, read_only=True)
    wb_do = openpyxl.load_workbook(path, data_only=True)
    try:
        assert wb.sheetnames == wb_ro.sheetnames == wb_do.sheetnames
        assert wb["_AllowedValues"].sheet_state == "hidden"
        for s in wb.sheetnames:
            ws = wb[s]
            assert ws.protection.sheet is False
            for row in ws.iter_rows():
                for cell in row:
                    val = cell.value
                    assert not (isinstance(val, str) and val.startswith("=")), (s, cell.coordinate)
                    assert cell.comment is None
                    if isinstance(val, str) and s == "Instructions":
                        assert not re.search(r"[\w.-]+@[\w.-]+", val), val
                        assert not re.search(r"\b\d{10}\b", val), val
        for s in wb.sheetnames[2:-1]:
            df = pd.read_excel(path, sheet_name=s, engine="openpyxl")
            assert df.shape[0] == 0
            assert df.shape[1] == wb[s].max_column
    finally:
        wb_ro.close()
        wb_do.close()


def test_allowed_values_match_json_schema_enums() -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    props = schema["properties"]
    defs = schema["$defs"]
    expected = {
        "subject_type": props["credit_structure"]["properties"]["subject_types"]["items"]["properties"]["code"]["enum"],
        "category": defs["assessmentComponent"]["properties"]["category"]["enum"],
        "aggregation_rule": defs["assessmentComponent"]["properties"]["aggregation_rule"]["enum"],
        "attendance_data_status": props["missing_value_policy"]["properties"]["allowed_attendance_statuses"]["items"]["enum"],
        "condonation_status": props["missing_value_policy"]["properties"]["allowed_condonation_statuses"]["items"]["enum"],
        "attempt_status": props["missing_value_policy"]["properties"]["allowed_attempt_statuses"]["items"]["enum"],
        "term_structure": props["academic_calendar"]["properties"]["term_structure"]["enum"],
        "scale_type": props["grading_system"]["properties"]["scale_type"]["enum"],
        "missing_graded_at_policy": props["missing_value_policy"]["properties"]["missing_graded_at_policy"]["enum"],
    }
    for path in (SUBJECT_XLSX, SEMESTER_XLSX):
        wb = openpyxl.load_workbook(path)
        ws_av = wb["_AllowedValues"]
        av = {}
        for c in range(1, ws_av.max_column + 1):
            key = ws_av.cell(1, c).value
            vals = [ws_av.cell(r, c).value for r in range(2, ws_av.max_row + 1) if ws_av.cell(r, c).value is not None]
            assert vals and len(vals) == len(set(vals)), key
            av[key] = vals
        assert len(av) == 27
        for key, exp_vals in expected.items():
            assert av[key] == exp_vals, f"{path.name}: enum mismatch for {key}"


def test_d4_byte_reproducibility_default_and_config(tmp_path: Path) -> None:
    mod = _load_generator()
    cfg = json.loads(EXAMPLE_CONFIG.read_text(encoding="utf-8"))

    sub1 = mod.generate_subject_template(tmp_path / "sub1.xlsx")
    sem1 = mod.generate_semester_template(tmp_path / "sem1.xlsx")
    sub_cfg1 = mod.generate_subject_template(tmp_path / "sub_cfg1.xlsx", config=cfg)
    sem_cfg1 = mod.generate_semester_template(tmp_path / "sem_cfg1.xlsx", config=cfg)

    time.sleep(1.2)

    sub2 = mod.generate_subject_template(tmp_path / "sub2.xlsx")
    sem2 = mod.generate_semester_template(tmp_path / "sem2.xlsx")
    sub_cfg2 = mod.generate_subject_template(tmp_path / "sub_cfg2.xlsx", config=cfg)
    sem_cfg2 = mod.generate_semester_template(tmp_path / "sem_cfg2.xlsx", config=cfg)

    assert _sha256(sub1) == _sha256(sub2)
    assert _sha256(sem1) == _sha256(sem2)
    assert _sha256(sub_cfg1) == _sha256(sub_cfg2)
    assert _sha256(sem_cfg1) == _sha256(sem_cfg2)


def test_adversarial_pasted_values_still_require_backend_validation(tmp_path: Path) -> None:
    """Copy-paste/ERP writes bypass OOXML validations, so backend ingestion validation remains mandatory."""
    sub_copy = tmp_path / "subject_adv.xlsx"
    sem_copy = tmp_path / "semester_adv.xlsx"
    shutil.copy2(SUBJECT_XLSX, sub_copy)
    shutil.copy2(SEMESTER_XLSX, sem_copy)

    wb = openpyxl.load_workbook(sub_copy)
    wb["Attendance_Snapshots"].append(
        ["SYNTH_0001", "NONEXISTENT_OFFER", "BAD_CP", "lms_clicks", "2026-09-10", "2026-09-01", 10, 15, 5, "INVALID_COND", 135.5, "recorded"]
    )
    wb["Assessment_Marks"].append(
        ["SYNTH_0001", "OFFER_A", "NONEXISTENT_COMP", 1, "TRUE", "FALSE", None, -5, 0, "scored", "2026-09-15", "2026-09-01"]
    )
    wb["Assessment_Marks"].append(
        ["SYNTH_0001", "OFFER_A", "NONEXISTENT_COMP", 1, "TRUE", "FALSE", None, 25, 30, "scored", "2026-09-15", "2026-09-16"]
    )
    wb.save(sub_copy)

    wb_sem = openpyxl.load_workbook(sem_copy)
    wb_sem["Final_Semester_Outcomes"].append(
        ["SYNTH_0001", "TERM1", 1, "initial_declaration", "TRUE", 11.5, 9.8, 20, 25, 4, 1, 1, 1, "pass_with_backlogs", "BAD_DET", "2026-12-20"]
    )
    wb_sem["Final_Semester_Outcomes"].append(
        ["SYNTH_0001", "TERM1", 1, "revaluation", "TRUE", 8.5, 8.5, 20, 20, 5, 0, 0, 0, "pass_all", None, "2027-01-05"]
    )
    wb_sem.save(sem_copy)

    df_marks = pd.read_excel(sub_copy, sheet_name="Assessment_Marks", engine="openpyxl")
    df_sem_out = pd.read_excel(sem_copy, sheet_name="Final_Semester_Outcomes", engine="openpyxl")
    assert df_marks.duplicated(subset=["anonymous_student_id", "offering_code", "component_code", "attempt_seq"], keep=False).sum() == 2
    assert df_sem_out.duplicated(subset=["anonymous_student_id", "semester_label", "outcome_revision_seq"], keep=False).sum() == 2
