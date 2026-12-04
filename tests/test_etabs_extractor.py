"""Unit tests for ETABS column geometry & top/bottom load extraction."""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from column_designer.etabs_extractor import ETABSExtractor
from column_designer.exporter import export_to_csv, export_to_json
from column_designer.mock_etabs import MockSapModel
from column_designer.models import ETABSUnits


class TestETABSExtractor(unittest.TestCase):
    def setUp(self) -> None:
        self.mock = MockSapModel(version_str="21.2.0", version_num=21.2)
        self.extractor = ETABSExtractor(self.mock)

    def test_model_info_and_supported_versions(self) -> None:
        info = self.extractor.get_model_info()
        self.assertTrue(info.is_supported_version)
        self.assertEqual(info.present_units, ETABSUnits.KN_M_C)
        self.assertEqual(len(info.available_combos), 4)

        for ver in (19.0, 20.1, 22.0, 24.0):
            m = MockSapModel(version_str=f"{ver}", version_num=ver)
            self.assertTrue(ETABSExtractor(m).get_model_info().is_supported_version)

        old_m = MockSapModel(version_str="18.1.1", version_num=18.1)
        self.assertFalse(ETABSExtractor(old_m).get_model_info().is_supported_version)

    def test_selected_columns_filters_beams_and_points(self) -> None:
        selected = self.extractor.get_selected_column_names()
        self.assertEqual(selected, ["42", "43"])

        with_beams = self.extractor.get_selected_column_names(include_non_column_frames=True)
        self.assertEqual(with_beams, ["42", "43", "99"])

    def test_geometry_and_top_bottom_normalization(self) -> None:
        _, cols = self.extractor.extract_selected_columns()
        self.assertEqual(len(cols), 2)

        c1, c2 = cols
        # C1: Standard bottom-to-top rectangular column
        self.assertEqual(c1.geometry.label, "C1")
        self.assertFalse(c1.geometry.reversed_orientation)
        self.assertAlmostEqual(c1.geometry.bottom_elevation, 0.0)
        self.assertAlmostEqual(c1.geometry.top_elevation, 4.0)
        self.assertAlmostEqual(c1.geometry.length, 4.0)
        self.assertEqual(c1.geometry.section.shape, "Rectangular")
        self.assertAlmostEqual(c1.geometry.section.depth_t3 or 0.0, 0.50)
        self.assertAlmostEqual(c1.geometry.section.width_t2 or 0.0, 0.50)

        # C1 bottom loads should be at station 0.0, top loads at station 4.0
        self.assertTrue(all(l.station == 0.0 and l.end_location == "Bottom" for l in c1.bottom_loads))
        self.assertTrue(all(l.station == 4.0 and l.end_location == "Top" for l in c1.top_loads))

        # C2: Modeled top-to-bottom circular column (7.5 -> 4.0)
        self.assertEqual(c2.geometry.label, "C2")
        self.assertTrue(c2.geometry.reversed_orientation)
        self.assertAlmostEqual(c2.geometry.bottom_elevation, 4.0)
        self.assertAlmostEqual(c2.geometry.top_elevation, 7.5)
        self.assertAlmostEqual(c2.geometry.length, 3.5)
        self.assertEqual(c2.geometry.section.shape, "Circular")
        self.assertAlmostEqual(c2.geometry.section.depth_t3 or 0.0, 0.60)

        # Because C2 is reversed, station 0.0 is TOP and station 3.5 is BOTTOM
        self.assertTrue(all(l.station == 0.0 and l.end_location == "Top" for l in c2.top_loads))
        self.assertTrue(all(l.station == 3.5 and l.end_location == "Bottom" for l in c2.bottom_loads))

    def test_combo_filtering(self) -> None:
        _, cols = self.extractor.extract_selected_columns(combo_names=["UDCon2 (1.2D+1.6L)"])
        self.assertEqual(len(cols[0].top_loads), 1)
        self.assertEqual(cols[0].top_loads[0].load_combo, "UDCon2 (1.2D+1.6L)")
        self.assertEqual(len(cols[0].bottom_loads), 1)

    def test_target_units_switches_and_restores(self) -> None:
        info, _ = self.extractor.extract_selected_columns(target_units=ETABSUnits.KIP_FT_F)
        self.assertEqual(info.present_units, ETABSUnits.KIP_FT_F)
        # Original units in MockSapModel must be restored
        self.assertEqual(self.mock.GetPresentUnits(), int(ETABSUnits.KN_M_C))

    def test_exporters(self) -> None:
        info, cols = self.extractor.extract_selected_columns()
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = export_to_json(Path(tmpdir) / "out.json", info, cols)
            csv_path = export_to_csv(Path(tmpdir) / "out.csv", info, cols)

            data = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(len(data["columns"]), 2)
            self.assertEqual(data["model_info"]["etabs_version"], "21.2.0")

            with csv_path.open("r", encoding="utf-8") as fh:
                rows = list(csv.reader(fh))
            # 1 header + 2 columns * 4 combos * 2 ends (Top+Bottom) = 17 rows
            self.assertEqual(len(rows), 17)


if __name__ == "__main__":
    unittest.main()
