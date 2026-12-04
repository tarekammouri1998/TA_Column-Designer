"""Export utilities for extracted ETABS column geometry and top/bottom design loads."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from column_designer.models import ColumnData, ETABSModelInfo


def export_to_json(
    filepath: str | Path,
    model_info: ETABSModelInfo,
    columns: list[ColumnData],
) -> Path:
    """Export model metadata, column geometry, and top/bottom loads to JSON."""
    path = Path(filepath)
    force_u, len_u, mom_u = model_info.present_units.labels
    payload = {
        "model_info": {
            "etabs_version": model_info.version_str,
            "version_number": model_info.version_number,
            "model_filename": model_info.model_filename,
            "units": {
                "enum": model_info.present_units.name,
                "force": force_u,
                "length": len_u,
                "moment": mom_u,
            },
            "is_locked": model_info.is_locked,
        },
        "columns": [col.to_dict() for col in columns],
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def export_to_csv(
    filepath: str | Path,
    model_info: ETABSModelInfo,
    columns: list[ColumnData],
) -> Path:
    """Export top and bottom design loads alongside column geometry summary to CSV."""
    path = Path(filepath)
    force_u, len_u, mom_u = model_info.present_units.labels

    headers = [
        "UniqueName",
        "Label",
        "Story",
        "Section",
        "Shape",
        "Material",
        f"Depth_T3 ({len_u})",
        f"Width_T2 ({len_u})",
        f"Length ({len_u})",
        f"Bottom_Z ({len_u})",
        f"Top_Z ({len_u})",
        "EndLocation",
        f"Station ({len_u})",
        "LoadCombo",
        "StepType",
        "StepNum",
        f"P ({force_u})",
        f"V2 ({force_u})",
        f"V3 ({force_u})",
        f"T ({mom_u})",
        f"M2 ({mom_u})",
        f"M3 ({mom_u})",
    ]

    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        for col in columns:
            g = col.geometry
            s = g.section
            all_loads = col.top_loads + col.bottom_loads
            if not all_loads:
                writer.writerow([
                    g.unique_name,
                    g.label,
                    g.story,
                    s.name,
                    s.shape,
                    s.material,
                    s.depth_t3 if s.depth_t3 is not None else "",
                    s.width_t2 if s.width_t2 is not None else "",
                    f"{g.length:.4f}",
                    f"{g.bottom_elevation:.4f}",
                    f"{g.top_elevation:.4f}",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                ])
                continue

            for load in all_loads:
                writer.writerow([
                    g.unique_name,
                    g.label,
                    g.story,
                    s.name,
                    s.shape,
                    s.material,
                    s.depth_t3 if s.depth_t3 is not None else "",
                    s.width_t2 if s.width_t2 is not None else "",
                    f"{g.length:.4f}",
                    f"{g.bottom_elevation:.4f}",
                    f"{g.top_elevation:.4f}",
                    load.end_location,
                    f"{load.station:.4f}",
                    load.load_combo,
                    load.step_type,
                    load.step_num,
                    f"{load.p:.4f}",
                    f"{load.v2:.4f}",
                    f"{load.v3:.4f}",
                    f"{load.t:.4f}",
                    f"{load.m2:.4f}",
                    f"{load.m3:.4f}",
                ])
    return path
