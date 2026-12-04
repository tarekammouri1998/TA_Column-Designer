# TA Column Designer

Desktop tool for extracting **selected column geometry** and **top/bottom design loads** from a running **CSI ETABS (v19 – v24)** model via the CSI OAPI.

## Features

- **CSI ETABS v19–v24 OAPI Connection**: Attaches to a running ETABS instance via `ETABSv1.Helper` / `CSI.ETABS.API.ETABSObject` (`comtypes`).
- **Selected Column Geometry**:
  - Unique name, label, and story
  - Bottom & top joint names and 3D coordinates `(X, Y, Z)`
  - Automatic top/bottom normalization even if a column was modeled top-to-bottom
  - Column length, height `ΔZ`, and local axis rotation angle
  - Section name, shape (Rectangular, Circular, I/Wide Flange, Box/Tube, Pipe), dimensions (`T3`, `T2`, or Diameter), material, `Area`, `I22`, `I33`
- **Top & Bottom Design Loads**:
  - Extracts `P`, `V2`, `V3`, `T`, `M2`, `M3` at both **Top** and **Bottom** stations for selected load combinations (`Results.FrameForce`)
  - Side-by-side Top vs. Bottom comparison table
  - Output unit selection (with automatic restoration of original ETABS model units)
- **Export**: Save extracted column geometry and loads to **CSV** or **JSON**.
- **Demo Mode**: Built-in `MockSapModel` for testing the UI and workflow without ETABS open.

## Setup (Windows)

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Usage

1. Open your structural model in **ETABS (v19–v24)** and run analysis so frame forces are available.
2. Select one or more columns in the ETABS viewport.
3. Launch `python main.py` and click **Connect to Running ETABS (v19–v24)**.
4. Choose the load combinations to extract and click **Extract Selected Columns**.
5. Inspect geometry and Top/Bottom loads in the tabs, or export to **CSV** / **JSON**.

## Running Tests

```bash
python -m unittest discover -s tests -v
```
