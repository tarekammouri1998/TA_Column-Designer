"""PySide6 Desktop GUI for TA Column Designer (ETABS v19-v24)."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from column_designer.etabs_connector import ETABSConnectionError, connect_to_running_etabs
from column_designer.etabs_extractor import ETABSExtractor
from column_designer.exporter import export_to_csv, export_to_json
from column_designer.mock_etabs import MockSapModel
from column_designer.models import ColumnData, ETABSModelInfo, ETABSUnits, StationForces


_APP_STYLESHEET = """
QMainWindow {
    background-color: #0f172a;
    color: #e2e8f0;
}
QWidget {
    color: #e2e8f0;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}
QGroupBox {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 8px;
    margin-top: 12px;
    padding: 12px 10px 10px 10px;
    font-weight: 600;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: #38bdf8;
}
QPushButton {
    background-color: #334155;
    border: 1px solid #475569;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #475569;
}
QPushButton:disabled {
    background-color: #1e293b;
    color: #64748b;
    border-color: #334155;
}
QPushButton#primaryBtn {
    background-color: #0284c7;
    border-color: #0ea5e9;
    color: #ffffff;
}
QPushButton#primaryBtn:hover {
    background-color: #0ea5e9;
}
QPushButton#connectBtn {
    background-color: #059669;
    border-color: #10b981;
    color: #ffffff;
}
QPushButton#connectBtn:hover {
    background-color: #10b981;
}
QLineEdit, QComboBox, QListWidget, QTableWidget {
    background-color: #0f172a;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 4px 8px;
    gridline-color: #334155;
}
QHeaderView::section {
    background-color: #1e293b;
    color: #cbd5e1;
    border: none;
    border-bottom: 1px solid #334155;
    border-right: 1px solid #334155;
    padding: 6px 8px;
    font-weight: 600;
}
QTabWidget::pane {
    border: 1px solid #334155;
    border-radius: 6px;
    background-color: #1e293b;
}
QTabBar::tab {
    background-color: #0f172a;
    border: 1px solid #334155;
    padding: 7px 14px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
}
QTabBar::tab:selected {
    background-color: #1e293b;
    color: #38bdf8;
    border-bottom-color: #1e293b;
}
QMessageBox {
    background-color: #1e293b;
}
QMessageBox QLabel {
    color: #e2e8f0;
}
"""


class ColumnDesignerWindow(QMainWindow):
    """Main window for extracting and inspecting ETABS column geometry and loads."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("TA Column Designer — ETABS OAPI (v19–v24)")
        self.resize(1340, 820)

        self._extractor: ETABSExtractor | None = None
        self._model_info: ETABSModelInfo | None = None
        self._columns: list[ColumnData] = []

        self._build_ui()
        self.setStyleSheet(_APP_STYLESHEET)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(12, 12, 12, 8)
        root_layout.setSpacing(10)

        # --- Top Connection Bar ---
        conn_bar = QHBoxLayout()
        self.connect_btn = QPushButton("Connect to Running ETABS (v19–v24)")
        self.connect_btn.setObjectName("connectBtn")
        self.connect_btn.clicked.connect(self.on_connect_etabs)

        self.demo_btn = QPushButton("Load Demo Model")
        self.demo_btn.clicked.connect(self.on_load_demo)

        self.units_combo = QComboBox()
        self.units_combo.addItem("Model Present Units", None)
        for u in (
            ETABSUnits.KN_M_C,
            ETABSUnits.KN_MM_C,
            ETABSUnits.KIP_FT_F,
            ETABSUnits.KIP_IN_F,
            ETABSUnits.N_MM_C,
            ETABSUnits.TON_M_C,
        ):
            f_u, l_u, _ = u.labels
            self.units_combo.addItem(f"{f_u}, {l_u} ({u.name})", u)

        self.status_badge = QLabel("Not Connected")
        self.status_badge.setStyleSheet(
            "background-color: #1e293b; border: 1px solid #475569; "
            "border-radius: 6px; padding: 6px 12px; color: #94a3b8;"
        )

        conn_bar.addWidget(self.connect_btn)
        conn_bar.addWidget(self.demo_btn)
        conn_bar.addSpacing(12)
        conn_bar.addWidget(QLabel("Output Units:"))
        conn_bar.addWidget(self.units_combo)
        conn_bar.addStretch(1)
        conn_bar.addWidget(self.status_badge)
        root_layout.addLayout(conn_bar)

        # --- Main Splitter ---
        main_splitter = QSplitter(Qt.Orientation.Horizontal)
        root_layout.addWidget(main_splitter, 1)

        # Left Panel: Load Combinations & Actions
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)

        combo_group = QGroupBox("Load Combinations")
        combo_layout = QVBoxLayout(combo_group)

        self.combo_search = QLineEdit()
        self.combo_search.setPlaceholderText("Filter combinations...")
        self.combo_search.textChanged.connect(self._filter_combos)
        combo_layout.addWidget(self.combo_search)

        btn_row = QHBoxLayout()
        sel_all_btn = QPushButton("Select All")
        sel_all_btn.clicked.connect(lambda: self._set_all_combos_checked(True))
        clear_btn = QPushButton("Clear")
        clear_btn.clicked.connect(lambda: self._set_all_combos_checked(False))
        btn_row.addWidget(sel_all_btn)
        btn_row.addWidget(clear_btn)
        combo_layout.addLayout(btn_row)

        self.combo_list = QListWidget()
        combo_layout.addWidget(self.combo_list, 1)

        self.include_non_col_chk = QCheckBox("Include non-column frames")
        combo_layout.addWidget(self.include_non_col_chk)

        self.extract_btn = QPushButton("Extract Selected Columns")
        self.extract_btn.setObjectName("primaryBtn")
        self.extract_btn.setEnabled(False)
        self.extract_btn.clicked.connect(self.on_extract_columns)
        combo_layout.addWidget(self.extract_btn)

        export_row = QHBoxLayout()
        self.export_csv_btn = QPushButton("Export CSV")
        self.export_csv_btn.setEnabled(False)
        self.export_csv_btn.clicked.connect(self.on_export_csv)
        self.export_json_btn = QPushButton("Export JSON")
        self.export_json_btn.setEnabled(False)
        self.export_json_btn.clicked.connect(self.on_export_json)
        export_row.addWidget(self.export_csv_btn)
        export_row.addWidget(self.export_json_btn)
        combo_layout.addLayout(export_row)

        left_layout.addWidget(combo_group)
        main_splitter.addWidget(left_widget)

        # Right Panel: Selected Columns Table + Geometry/Loads Tabs
        right_splitter = QSplitter(Qt.Orientation.Vertical)

        col_group = QGroupBox("Extracted Selected Columns")
        col_layout = QVBoxLayout(col_group)
        self.columns_table = QTableWidget(0, 10)
        self.columns_table.setHorizontalHeaderLabels([
            "Unique Name",
            "Label",
            "Story",
            "Section",
            "Shape",
            "Dimensions",
            "Material",
            "Length",
            "Bottom Z",
            "Top Z",
        ])
        self.columns_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.columns_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.columns_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.columns_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.columns_table.itemSelectionChanged.connect(self._on_column_selected)
        col_layout.addWidget(self.columns_table)
        right_splitter.addWidget(col_group)

        # Detail Tabs
        self.detail_tabs = QTabWidget()

        # Tab 1: Geometry Details
        geom_tab = QWidget()
        geom_form = QFormLayout(geom_tab)
        geom_form.setContentsMargins(16, 16, 16, 16)
        geom_form.setSpacing(10)
        self._geom_labels: dict[str, QLabel] = {}
        for key, title in (
            ("id", "Column ID / Story:"),
            ("section", "Section & Material:"),
            ("dims", "Cross-Section Dimensions:"),
            ("props", "Section Area / I22 / I33:"),
            ("bottom_pt", "Bottom Joint (X, Y, Z):"),
            ("top_pt", "Top Joint (X, Y, Z):"),
            ("length", "Length / Height ΔZ:"),
            ("angle", "Local Axis Angle:"),
            ("orientation_note", "Modeling Orientation:"),
        ):
            lbl = QLabel("—")
            lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self._geom_labels[key] = lbl
            geom_form.addRow(QLabel(title), lbl)
        self.detail_tabs.addTab(geom_tab, "Column Geometry")

        # Tab 2: Top End Loads
        self.top_loads_table = self._create_forces_table()
        self.detail_tabs.addTab(self.top_loads_table, "Top End Loads")

        # Tab 3: Bottom End Loads
        self.bottom_loads_table = self._create_forces_table()
        self.detail_tabs.addTab(self.bottom_loads_table, "Bottom End Loads")

        # Tab 4: Top vs Bottom Comparison
        self.compare_table = QTableWidget(0, 11)
        self.compare_table.setHorizontalHeaderLabels([
            "Load Combo",
            "Step",
            "Top P",
            "Bot P",
            "Top M2",
            "Bot M2",
            "Top M3",
            "Bot M3",
            "Top V2",
            "Bot V2",
            "Top V3 / Bot V3",
        ])
        self.compare_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.compare_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.detail_tabs.addTab(self.compare_table, "Top vs Bottom Summary")

        right_splitter.addWidget(self.detail_tabs)
        right_splitter.setSizes([240, 440])

        main_splitter.addWidget(right_splitter)
        main_splitter.setSizes([310, 1000])

        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Ready. Connect to a running ETABS (v19–v24) model or load Demo.")

    def _create_forces_table(self) -> QTableWidget:
        table = QTableWidget(0, 9)
        table.setHorizontalHeaderLabels([
            "Load Combo",
            "Step Type",
            "Station",
            "P",
            "V2",
            "V3",
            "T",
            "M2",
            "M3",
        ])
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        return table

    def on_connect_etabs(self) -> None:
        try:
            _etabs_obj, sap_model = connect_to_running_etabs()
            self._attach_sap_model(sap_model, is_demo=False)
        except ETABSConnectionError as exc:
            QMessageBox.warning(self, "ETABS Connection Failed", str(exc))
            self.statusBar().showMessage(f"Connection failed: {exc}")

    def on_load_demo(self) -> None:
        mock_model = MockSapModel()
        self._attach_sap_model(mock_model, is_demo=True)

    def _attach_sap_model(self, sap_model: object, is_demo: bool) -> None:
        self._extractor = ETABSExtractor(sap_model)
        self._model_info = self._extractor.get_model_info()
        info = self._model_info

        prefix = "[DEMO] " if is_demo else ""
        ver_note = "" if info.is_supported_version else " (Outside v19–v24)"
        lock_txt = "Locked" if info.is_locked else "Unlocked"
        f_u, l_u, _ = info.present_units.labels

        self.status_badge.setText(
            f"{prefix}ETABS v{info.version_str}{ver_note} | {Path(info.model_filename).name} | "
            f"{f_u}, {l_u} | {lock_txt}"
        )
        self.status_badge.setStyleSheet(
            "background-color: #064e3b; border: 1px solid #10b981; "
            "border-radius: 6px; padding: 6px 12px; color: #ecfdf5;"
        )

        self.combo_list.clear()
        for combo in info.available_combos:
            item = QListWidgetItem(combo)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            self.combo_list.addItem(item)

        self.extract_btn.setEnabled(True)
        self.statusBar().showMessage(
            f"Connected to {prefix}ETABS v{info.version_str}. "
            "Select columns in ETABS, choose load combinations, and click 'Extract Selected Columns'."
        )

    def _filter_combos(self, text: str) -> None:
        query = text.strip().lower()
        for i in range(self.combo_list.count()):
            item = self.combo_list.item(i)
            item.setHidden(query not in item.text().lower())

    def _set_all_combos_checked(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for i in range(self.combo_list.count()):
            item = self.combo_list.item(i)
            if not item.isHidden():
                item.setCheckState(state)

    def _selected_combos(self) -> list[str]:
        combos: list[str] = []
        for i in range(self.combo_list.count()):
            item = self.combo_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                combos.append(item.text())
        return combos

    def on_extract_columns(self) -> None:
        if self._extractor is None:
            return

        selected_combos = self._selected_combos()
        target_units = self.units_combo.currentData()
        include_non_col = self.include_non_col_chk.isChecked()

        try:
            model_info, columns = self._extractor.extract_selected_columns(
                combo_names=selected_combos,
                target_units=target_units,
                include_non_column_frames=include_non_col,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Extraction Error", str(exc))
            self.statusBar().showMessage(f"Extraction failed: {exc}")
            return

        self._model_info = model_info
        self._columns = columns
        self._populate_columns_table()

        has_cols = len(columns) > 0
        self.export_csv_btn.setEnabled(has_cols)
        self.export_json_btn.setEnabled(has_cols)

        if not has_cols:
            QMessageBox.information(
                self,
                "No Columns Selected",
                "No column objects are currently selected in ETABS. "
                "Select one or more columns in the ETABS model and try again.",
            )
            self.statusBar().showMessage("No selected columns found in ETABS.")
        else:
            self.columns_table.selectRow(0)
            self.statusBar().showMessage(
                f"Extracted {len(columns)} column(s) across {len(selected_combos)} load combo(s)."
            )

    def _populate_columns_table(self) -> None:
        assert self._model_info is not None
        _, len_u, _ = self._model_info.present_units.labels
        self.columns_table.setHorizontalHeaderLabels([
            "Unique Name",
            "Label",
            "Story",
            "Section",
            "Shape",
            f"Dimensions ({len_u})",
            "Material",
            f"Length ({len_u})",
            f"Bottom Z ({len_u})",
            f"Top Z ({len_u})",
        ])

        self.columns_table.setRowCount(len(self._columns))
        for row, col in enumerate(self._columns):
            g = col.geometry
            s = g.section
            vals = [
                g.unique_name,
                g.label,
                g.story,
                s.name,
                s.shape,
                s.dimensions_summary,
                s.material or "—",
                f"{g.length:.3f}",
                f"{g.bottom_elevation:.3f}",
                f"{g.top_elevation:.3f}",
            ]
            for c_idx, val in enumerate(vals):
                item = QTableWidgetItem(val)
                if c_idx >= 7:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.columns_table.setItem(row, c_idx, item)

    def _on_column_selected(self) -> None:
        row = self.columns_table.currentRow()
        if row < 0 or row >= len(self._columns) or self._model_info is None:
            return

        col = self._columns[row]
        g = col.geometry
        s = g.section
        f_u, l_u, m_u = self._model_info.present_units.labels

        self._geom_labels["id"].setText(f"{g.label} (Unique: {g.unique_name}) — {g.story}")
        self._geom_labels["section"].setText(f"{s.name} ({s.shape}) | Material: {s.material or 'N/A'}")
        self._geom_labels["dims"].setText(f"{s.dimensions_summary} {l_u}")
        area_txt = f"{s.area:.4g} {l_u}²" if s.area is not None else "N/A"
        i22_txt = f"{s.i22:.4g}" if s.i22 is not None else "N/A"
        i33_txt = f"{s.i33:.4g}" if s.i33 is not None else "N/A"
        self._geom_labels["props"].setText(f"A = {area_txt}, I22 = {i22_txt}, I33 = {i33_txt} {l_u}⁴")
        self._geom_labels["bottom_pt"].setText(
            f"Joint {g.bottom_point.name}: ({g.bottom_point.x:.3f}, {g.bottom_point.y:.3f}, {g.bottom_point.z:.3f}) {l_u}"
        )
        self._geom_labels["top_pt"].setText(
            f"Joint {g.top_point.name}: ({g.top_point.x:.3f}, {g.top_point.y:.3f}, {g.top_point.z:.3f}) {l_u}"
        )
        self._geom_labels["length"].setText(f"L = {g.length:.3f} {l_u} | ΔZ = {g.height_dz:.3f} {l_u}")
        self._geom_labels["angle"].setText(f"{g.local_axis_angle:.2f}°")
        self._geom_labels["orientation_note"].setText(
            "Modeled Top-to-Bottom (automatically normalized)"
            if g.reversed_orientation
            else "Standard Bottom-to-Top"
        )

        self._populate_forces_table(self.top_loads_table, col.top_loads, f_u, l_u, m_u)
        self._populate_forces_table(self.bottom_loads_table, col.bottom_loads, f_u, l_u, m_u)
        self._populate_comparison_table(col, f_u, m_u)

    def _populate_forces_table(
        self,
        table: QTableWidget,
        loads: list[StationForces],
        f_u: str,
        l_u: str,
        m_u: str,
    ) -> None:
        table.setHorizontalHeaderLabels([
            "Load Combo",
            "Step Type",
            f"Station ({l_u})",
            f"P ({f_u})",
            f"V2 ({f_u})",
            f"V3 ({f_u})",
            f"T ({m_u})",
            f"M2 ({m_u})",
            f"M3 ({m_u})",
        ])
        table.setRowCount(len(loads))
        for r, ld in enumerate(loads):
            vals = [
                ld.load_combo,
                ld.step_type or "—",
                f"{ld.station:.3f}",
                f"{ld.p:.2f}",
                f"{ld.v2:.2f}",
                f"{ld.v3:.2f}",
                f"{ld.t:.2f}",
                f"{ld.m2:.2f}",
                f"{ld.m3:.2f}",
            ]
            for c, val in enumerate(vals):
                item = QTableWidgetItem(val)
                if c >= 2:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                table.setItem(r, c, item)

    def _populate_comparison_table(self, col: ColumnData, f_u: str, m_u: str) -> None:
        self.compare_table.setHorizontalHeaderLabels([
            "Load Combo",
            "Step",
            f"Top P ({f_u})",
            f"Bot P ({f_u})",
            f"Top M2 ({m_u})",
            f"Bot M2 ({m_u})",
            f"Top M3 ({m_u})",
            f"Bot M3 ({m_u})",
            f"Top V2 ({f_u})",
            f"Bot V2 ({f_u})",
            f"Top/Bot V3 ({f_u})",
        ])
        top_map = {(l.load_combo, l.step_type): l for l in col.top_loads}
        bot_map = {(l.load_combo, l.step_type): l for l in col.bottom_loads}
        keys = list(dict.fromkeys(list(top_map.keys()) + list(bot_map.keys())))

        self.compare_table.setRowCount(len(keys))
        for r, key in enumerate(keys):
            t_l = top_map.get(key)
            b_l = bot_map.get(key)
            vals = [
                key[0],
                key[1] or "—",
                f"{t_l.p:.2f}" if t_l else "—",
                f"{b_l.p:.2f}" if b_l else "—",
                f"{t_l.m2:.2f}" if t_l else "—",
                f"{b_l.m2:.2f}" if b_l else "—",
                f"{t_l.m3:.2f}" if t_l else "—",
                f"{b_l.m3:.2f}" if b_l else "—",
                f"{t_l.v2:.2f}" if t_l else "—",
                f"{b_l.v2:.2f}" if b_l else "—",
                f"{t_l.v3:.2f} / {b_l.v3:.2f}" if (t_l and b_l) else "—",
            ]
            for c, val in enumerate(vals):
                item = QTableWidgetItem(val)
                if c >= 2:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.compare_table.setItem(r, c, item)

    def on_export_csv(self) -> None:
        if not self._columns or self._model_info is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Column Data to CSV", "etabs_columns.csv", "CSV Files (*.csv)"
        )
        if path:
            export_to_csv(path, self._model_info, self._columns)
            self.statusBar().showMessage(f"Exported CSV to {path}")

    def on_export_json(self) -> None:
        if not self._columns or self._model_info is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Column Data to JSON", "etabs_columns.json", "JSON Files (*.json)"
        )
        if path:
            export_to_json(path, self._model_info, self._columns)
            self.statusBar().showMessage(f"Exported JSON to {path}")


def run_gui() -> int:
    """Launch the PySide6 Column Designer desktop application."""
    app = QApplication(sys.argv)
    app.setFont(QFont("Segoe UI", 10))
    window = ColumnDesignerWindow()
    window.show()
    return app.exec()
