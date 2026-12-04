"""CSI ETABS OAPI (v19-v24) extractor for selected column geometry and top/bottom loads."""

from __future__ import annotations

import math
from typing import Any

from column_designer.etabs_connector import ETABSAPIError, check_ret
from column_designer.models import (
    ColumnData,
    ColumnGeometry,
    ColumnSection,
    ETABSModelInfo,
    ETABSUnits,
    Point3D,
    StationForces,
)

# eItemTypeElm.ObjectElm = 0
_OBJECT_ELM = 0
# eObjectType: 2 = Frame
_OBJ_TYPE_FRAME = 2
# eFrameDesignOrientation: 1 = Column
_ORIENTATION_COLUMN = 1

_FRAME_PROP_TYPES = {
    1: "I / Wide Flange",
    2: "Channel",
    3: "Tee",
    4: "Angle",
    5: "Double Angle",
    6: "Box / Tube",
    7: "Pipe",
    8: "Rectangular",
    9: "Circular",
    10: "Pipe",
    11: "General",
    12: "DbChannel",
    13: "Auto Select",
    14: "SD Section",
}


class ETABSExtractor:
    """Extracts selected column geometry and top/bottom design loads from ETABS SapModel."""

    def __init__(self, sap_model: Any) -> None:
        self.sap_model = sap_model

    def get_model_info(self) -> ETABSModelInfo:
        """Retrieve ETABS version, open model filename, units, lock state, and combos."""
        ver_res = self.sap_model.GetVersion()
        version_str = str(ver_res[0])
        version_num = float(ver_res[1])
        check_ret(int(ver_res[2]), "GetVersion")

        raw_filename = self.sap_model.GetModelFilename(True)
        model_filename = str(raw_filename[0] if isinstance(raw_filename, tuple) else raw_filename)

        raw_units = self.sap_model.GetPresentUnits()
        units_val = int(raw_units[0] if isinstance(raw_units, tuple) else raw_units)
        present_units = ETABSUnits(units_val)

        raw_locked = self.sap_model.GetModelIsLocked()
        is_locked = bool(raw_locked[0] if isinstance(raw_locked, tuple) else raw_locked)

        combos = self.get_load_combinations()

        return ETABSModelInfo(
            version_str=version_str,
            version_number=version_num,
            model_filename=model_filename,
            present_units=present_units,
            is_locked=is_locked,
            available_combos=combos,
        )

    def get_load_combinations(self) -> list[str]:
        """Return all defined load combination names in the ETABS model."""
        count, names, ret = self.sap_model.RespCombo.GetNameList()
        check_ret(int(ret), "RespCombo.GetNameList")
        if not count or not names:
            return []
        return [str(n) for n in names]

    def get_selected_column_names(self, include_non_column_frames: bool = False) -> list[str]:
        """Return unique names of currently selected column frame objects in ETABS."""
        num_items, obj_types, obj_names, ret = self.sap_model.SelectObj.GetSelected()
        check_ret(int(ret), "SelectObj.GetSelected")
        if not num_items or not obj_types or not obj_names:
            return []

        selected_columns: list[str] = []
        for obj_type, obj_name in zip(obj_types, obj_names):
            if int(obj_type) != _OBJ_TYPE_FRAME:
                continue
            name = str(obj_name)
            if include_non_column_frames or self._is_column(name):
                selected_columns.append(name)
        return selected_columns

    def _is_column(self, frame_name: str) -> bool:
        """Check whether a frame object is a column using ETABS design orientation."""
        try:
            orientation, ret = self.sap_model.FrameObj.GetDesignOrientation(frame_name)
            if int(ret) == 0:
                return int(orientation) == _ORIENTATION_COLUMN
        except Exception:
            pass

        # Fallback: geometric verticality check if GetDesignOrientation is unavailable
        pt1, pt2, ret = self.sap_model.FrameObj.GetPoints(frame_name)
        if int(ret) != 0:
            return False
        x1, y1, z1, r1 = self.sap_model.PointObj.GetCoordCartesian(pt1)
        x2, y2, z2, r2 = self.sap_model.PointObj.GetCoordCartesian(pt2)
        if int(r1) != 0 or int(r2) != 0:
            return False
        dz = abs(float(z2) - float(z1))
        dxy = math.hypot(float(x2) - float(x1), float(y2) - float(y1))
        return dz > 1e-6 and dz >= dxy

    def extract_column_geometry(self, frame_name: str) -> ColumnGeometry:
        """Extract geometry, coordinates, story/label, and section properties for a column."""
        pt1_name, pt2_name, ret = self.sap_model.FrameObj.GetPoints(frame_name)
        check_ret(int(ret), f"FrameObj.GetPoints({frame_name})")

        x1, y1, z1, r1 = self.sap_model.PointObj.GetCoordCartesian(pt1_name)
        check_ret(int(r1), f"PointObj.GetCoordCartesian({pt1_name})")
        x2, y2, z2, r2 = self.sap_model.PointObj.GetCoordCartesian(pt2_name)
        check_ret(int(r2), f"PointObj.GetCoordCartesian({pt2_name})")

        p1 = Point3D(str(pt1_name), float(x1), float(y1), float(z1))
        p2 = Point3D(str(pt2_name), float(x2), float(y2), float(z2))

        if p2.z >= p1.z:
            bottom_pt, top_pt = p1, p2
            reversed_orientation = False
        else:
            bottom_pt, top_pt = p2, p1
            reversed_orientation = True

        length = math.sqrt((p2.x - p1.x) ** 2 + (p2.y - p1.y) ** 2 + (p2.z - p1.z) ** 2)

        label, story, ret = self.sap_model.FrameObj.GetLabelFromName(frame_name)
        check_ret(int(ret), f"FrameObj.GetLabelFromName({frame_name})")

        ang, _advanced, ret = self.sap_model.FrameObj.GetLocalAxes(frame_name)
        check_ret(int(ret), f"FrameObj.GetLocalAxes({frame_name})")

        prop_name, _s_auto, ret = self.sap_model.FrameObj.GetSection(frame_name)
        check_ret(int(ret), f"FrameObj.GetSection({frame_name})")

        section = self._extract_section(str(prop_name))

        return ColumnGeometry(
            unique_name=frame_name,
            label=str(label),
            story=str(story),
            bottom_point=bottom_pt,
            top_point=top_pt,
            length=length,
            local_axis_angle=float(ang),
            section=section,
            reversed_orientation=reversed_orientation,
        )

    def _extract_section(self, prop_name: str) -> ColumnSection:
        """Extract section shape, dimensions, material, and area/inertia properties."""
        prop_type_id = -1
        shape = "Other"
        material = ""
        depth_t3: float | None = None
        width_t2: float | None = None

        try:
            prop_type_res, ret = self.sap_model.PropFrame.GetTypeOAPI(prop_name)
            if int(ret) == 0:
                prop_type_id = int(prop_type_res)
                shape = _FRAME_PROP_TYPES.get(prop_type_id, f"Type {prop_type_id}")
        except Exception:
            pass

        try:
            if prop_type_id == 8:  # Rectangular
                _fn, mat, t3, t2, *_rest, ret = self.sap_model.PropFrame.GetRectangle(prop_name)
                if int(ret) == 0:
                    material, depth_t3, width_t2 = str(mat), float(t3), float(t2)
            elif prop_type_id == 9:  # Circular
                _fn, mat, t3, *_rest, ret = self.sap_model.PropFrame.GetCircle(prop_name)
                if int(ret) == 0:
                    material, depth_t3, width_t2 = str(mat), float(t3), float(t3)
            elif prop_type_id == 1:  # I / Wide Flange
                _fn, mat, t3, t2, *_rest, ret = self.sap_model.PropFrame.GetISection(prop_name)
                if int(ret) == 0:
                    material, depth_t3, width_t2 = str(mat), float(t3), float(t2)
            elif prop_type_id == 6:  # Box / Tube
                _fn, mat, t3, t2, *_rest, ret = self.sap_model.PropFrame.GetTube(prop_name)
                if int(ret) == 0:
                    material, depth_t3, width_t2 = str(mat), float(t3), float(t2)
            elif prop_type_id in (7, 10):  # Pipe
                _fn, mat, t3, _tw, *_rest, ret = self.sap_model.PropFrame.GetPipe(prop_name)
                if int(ret) == 0:
                    material, depth_t3, width_t2 = str(mat), float(t3), float(t3)
        except Exception:
            pass

        area = i22 = i33 = None
        try:
            props = self.sap_model.PropFrame.GetSectProps(prop_name)
            if int(props[-1]) == 0:
                area = float(props[0])
                i22 = float(props[4])
                i33 = float(props[5])
        except Exception:
            pass

        return ColumnSection(
            name=prop_name,
            shape=shape,
            material=material,
            depth_t3=depth_t3,
            width_t2=width_t2,
            area=area,
            i22=i22,
            i33=i33,
        )

    def select_combos_for_output(self, combo_names: list[str]) -> None:
        """Configure ETABS output setup so only the requested combos are returned."""
        ret = self.sap_model.Results.Setup.DeselectAllCasesAndCombosForOutput()
        check_ret(int(ret), "Results.Setup.DeselectAllCasesAndCombosForOutput")
        for combo in combo_names:
            ret_c = self.sap_model.Results.Setup.SetComboSelectedForOutput(combo, True)
            check_ret(int(ret_c), f"Results.Setup.SetComboSelectedForOutput({combo})")

    def extract_column_loads(
        self,
        frame_name: str,
        geometry: ColumnGeometry,
        combo_names: list[str] | None = None,
    ) -> tuple[list[StationForces], list[StationForces]]:
        """Extract design forces (P, V2, V3, T, M2, M3) at Top and Bottom stations.

        Returns:
            (top_loads, bottom_loads)
        """
        if combo_names is not None:
            if not combo_names:
                return [], []
            self.select_combos_for_output(combo_names)

        res = self.sap_model.Results.FrameForce(frame_name, _OBJECT_ELM)
        (
            num_results,
            _obj,
            obj_sta,
            _elm,
            _elm_sta,
            load_case,
            step_type,
            step_num,
            p,
            v2,
            v3,
            t,
            m2,
            m3,
            ret,
        ) = res
        check_ret(int(ret), f"Results.FrameForce({frame_name})")

        if not num_results or not obj_sta:
            return [], []

        stations = [float(s) for s in obj_sta]
        min_sta = min(stations)
        max_sta = max(stations)
        tol = 1e-5 * max(geometry.length, 1.0)

        top_loads: list[StationForces] = []
        bottom_loads: list[StationForces] = []

        for idx in range(int(num_results)):
            sta = stations[idx]
            is_start = abs(sta - min_sta) <= tol
            is_end = abs(sta - max_sta) <= tol
            if not (is_start or is_end):
                continue

            if not geometry.reversed_orientation:
                end_loc = "Bottom" if is_start else "Top"
            else:
                end_loc = "Top" if is_start else "Bottom"

            entry = StationForces(
                load_combo=str(load_case[idx]),
                step_type=str(step_type[idx] or ""),
                step_num=float(step_num[idx]) if step_num[idx] is not None else 0.0,
                station=sta,
                end_location=end_loc,
                p=float(p[idx]),
                v2=float(v2[idx]),
                v3=float(v3[idx]),
                t=float(t[idx]),
                m2=float(m2[idx]),
                m3=float(m3[idx]),
            )
            if end_loc == "Top":
                top_loads.append(entry)
            else:
                bottom_loads.append(entry)

        return top_loads, bottom_loads

    def extract_selected_columns(
        self,
        combo_names: list[str] | None = None,
        target_units: ETABSUnits | None = None,
        include_non_column_frames: bool = False,
    ) -> tuple[ETABSModelInfo, list[ColumnData]]:
        """Extract geometry and top/bottom loads for all currently selected columns."""
        model_info = self.get_model_info()
        original_units = model_info.present_units

        units_changed = target_units is not None and target_units != original_units
        if units_changed and target_units is not None:
            ret = self.sap_model.SetPresentUnits(int(target_units))
            check_ret(int(ret), f"SetPresentUnits({target_units.name})")
            model_info = ETABSModelInfo(
                version_str=model_info.version_str,
                version_number=model_info.version_number,
                model_filename=model_info.model_filename,
                present_units=target_units,
                is_locked=model_info.is_locked,
                available_combos=model_info.available_combos,
            )

        try:
            selected_names = self.get_selected_column_names(
                include_non_column_frames=include_non_column_frames
            )
            if not selected_names:
                return model_info, []

            if combo_names is not None and combo_names:
                self.select_combos_for_output(combo_names)

            results: list[ColumnData] = []
            for name in selected_names:
                geom = self.extract_column_geometry(name)
                # Pass None so we don't re-select combos on every column
                top_loads, bottom_loads = (
                    ([], [])
                    if combo_names is not None and len(combo_names) == 0
                    else self.extract_column_loads(name, geom, combo_names=None)
                )
                results.append(
                    ColumnData(
                        geometry=geom,
                        top_loads=top_loads,
                        bottom_loads=bottom_loads,
                    )
                )
            return model_info, results
        finally:
            if units_changed:
                try:
                    self.sap_model.SetPresentUnits(int(original_units))
                except Exception as exc:
                    raise ETABSAPIError(
                        f"Extracted data, but failed to restore original ETABS units: {exc}"
                    ) from exc
