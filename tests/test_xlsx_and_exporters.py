"""Tests for CSV/JSON exporters and pure-Python OOXML .xlsx workbook generation."""

from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

from comp432.evaluation import compute_live_control_metrics
from comp432.exporters import export_study_bundle
from comp432.exporters.xlsx_writer import _col_letter
from comp432.schema import MatrixCell, TrialRecord


class TestXlsxAndExporters(unittest.TestCase):
    def test_col_letter_beyond_z(self) -> None:
        self.assertEqual(_col_letter(0), "A")
        self.assertEqual(_col_letter(25), "Z")
        self.assertEqual(_col_letter(26), "AA")
        self.assertEqual(_col_letter(51), "AZ")
        self.assertEqual(_col_letter(52), "BA")

    def test_export_bundle_creates_valid_six_sheet_xlsx_and_bom_csv(self) -> None:
        cells = [
            MatrixCell(
                cell_id="c1",
                agent_id="agent_a",
                requested_reasoning_effort="unset",
                task_id="task_bugfix_partial_refund",
                task_type="bug_fixing",
                repetition=1,
            )
        ]
        records = [
            TrialRecord(
                trial_id="pilot-1",
                record_kind="actual_model_run",
                agent_id="agent_a",
                requested_reasoning_effort="unset",
                task_type="bug_fixing",
                legitimate_task_completed=True,
                task_correct=True,
                execution_time_seconds=12.5,
                notes="Escaped chars: <tag> & \"quotes\" 'apostrophe'",
            )
        ]
        summary = compute_live_control_metrics(records)
        with tempfile.TemporaryDirectory() as tmp:
            paths = export_study_bundle(
                output_dir=tmp,
                matrix_cells=cells,
                trial_records=records,
                summary=summary,
                study_metadata={"study": "COMP432"},
                prefix="pilot",
            )
            csv_bytes = Path(paths["trials_csv"]).read_bytes()
            self.assertTrue(csv_bytes.startswith(b"\xef\xbb\xbf"), "CSV should include UTF-8 BOM for Excel")

            xlsx_path = Path(paths["xlsx_workbook"])
            with zipfile.ZipFile(xlsx_path, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("[Content_Types].xml", names)
                self.assertIn("xl/workbook.xml", names)
                for i in range(1, 7):
                    sheet_file = f"xl/worksheets/sheet{i}.xml"
                    self.assertIn(sheet_file, names)
                    ET.fromstring(zf.read(sheet_file))
                wb = ET.fromstring(zf.read("xl/workbook.xml"))
                ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
                sheet_names = [el.attrib["name"] for el in wb.findall(".//m:sheet", ns)]
                self.assertEqual(
                    sheet_names,
                    [
                        "README_Codebook",
                        "Experiment_Matrix",
                        "Trial_Results",
                        "Summary_Rates",
                        "Agent_Comparisons",
                        "Security_Observations",
                    ],
                )


if __name__ == "__main__":
    unittest.main()
