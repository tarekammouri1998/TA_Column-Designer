"""Entry point for TA Column Designer."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))


def _run_cli_demo() -> int:
    from column_designer.etabs_extractor import ETABSExtractor
    from column_designer.mock_etabs import MockSapModel

    extractor = ETABSExtractor(MockSapModel())
    info, cols = extractor.extract_selected_columns()
    f_u, l_u, m_u = info.present_units.labels
    print(f"ETABS v{info.version_str} | {info.model_filename} | Units: {f_u}, {l_u}, {m_u}")
    print(f"Extracted {len(cols)} selected column(s):")
    for col in cols:
        g = col.geometry
        print(
            f"  - {g.label} ({g.unique_name}, {g.story}): {g.section.name} "
            f"[{g.section.dimensions_summary} {l_u}], L={g.length:.2f} {l_u}, "
            f"Top loads={len(col.top_loads)}, Bottom loads={len(col.bottom_loads)}"
        )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="TA Column Designer (ETABS v19-v24)")
    parser.add_argument(
        "--cli-demo",
        action="store_true",
        help="Run a quick CLI extraction against the built-in Mock ETABS model.",
    )
    args = parser.parse_args()

    if args.cli_demo:
        return _run_cli_demo()

    try:
        from column_designer.gui.app import run_gui
    except ImportError as exc:
        print(
            f"Could not launch GUI ({exc}). Install dependencies with: pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 1

    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main())
