"""Mock ETABS SapModel simulating CSI OAPI v19-v24 for testing and demo mode."""

from __future__ import annotations

from dataclasses import dataclass

from column_designer.models import ETABSUnits


@dataclass
class _MockColumnSpec:
    unique_name: str
    label: str
    story: str
    pt1: tuple[str, float, float, float]
    pt2: tuple[str, float, float, float]
    section: str
    shape_type: int
    material: str
    t3: float
    t2: float
    ang: float
    orientation: int = 1  # 1 = Column


class _MockSelectObj:
    def __init__(self, selected: list[tuple[int, str]]) -> None:
        self._selected = selected

    def GetSelected(self) -> tuple[int, list[int], list[str], int]:
        types = [t for t, _ in self._selected]
        names = [n for _, n in self._selected]
        return len(self._selected), types, names, 0


class _MockPointObj:
    def __init__(self, coords: dict[str, tuple[float, float, float]]) -> None:
        self._coords = coords

    def GetCoordCartesian(self, name: str) -> tuple[float, float, float, int]:
        if name not in self._coords:
            return 0.0, 0.0, 0.0, 1
        x, y, z = self._coords[name]
        return x, y, z, 0


class _MockFrameObj:
    def __init__(self, columns: dict[str, _MockColumnSpec]) -> None:
        self._cols = columns

    def GetDesignOrientation(self, name: str) -> tuple[int, int]:
        if name not in self._cols:
            return 0, 1
        return self._cols[name].orientation, 0

    def GetPoints(self, name: str) -> tuple[str, str, int]:
        if name not in self._cols:
            return "", "", 1
        c = self._cols[name]
        return c.pt1[0], c.pt2[0], 0

    def GetLabelFromName(self, name: str) -> tuple[str, str, int]:
        if name not in self._cols:
            return "", "", 1
        c = self._cols[name]
        return c.label, c.story, 0

    def GetLocalAxes(self, name: str) -> tuple[float, bool, int]:
        if name not in self._cols:
            return 0.0, False, 1
        return self._cols[name].ang, False, 0

    def GetSection(self, name: str) -> tuple[str, str, int]:
        if name not in self._cols:
            return "", "", 1
        return self._cols[name].section, "", 0


class _MockPropFrame:
    def __init__(self, columns: dict[str, _MockColumnSpec]) -> None:
        self._sections = {c.section: c for c in columns.values()}

    def GetTypeOAPI(self, name: str) -> tuple[int, int]:
        if name not in self._sections:
            return 0, 1
        return self._sections[name].shape_type, 0

    def GetRectangle(
        self, name: str
    ) -> tuple[str, str, float, float, int, str, str, int]:
        c = self._sections[name]
        return "", c.material, c.t3, c.t2, 0, "", "", 0

    def GetCircle(self, name: str) -> tuple[str, str, float, int, str, str, int]:
        c = self._sections[name]
        return "", c.material, c.t3, 0, "", "", 0

    def GetSectProps(
        self, name: str
    ) -> tuple[float, float, float, float, float, float, float, float, float, float, float, float, int]:
        c = self._sections[name]
        if c.shape_type == 9:
            import math

            r = c.t3 / 2.0
            area = math.pi * r * r
            i = math.pi * (c.t3**4) / 64.0
            return area, area * 0.9, area * 0.9, i * 2, i, i, 0, 0, 0, 0, 0, 0, 0
        area = c.t3 * c.t2
        i22 = c.t3 * (c.t2**3) / 12.0
        i33 = c.t2 * (c.t3**3) / 12.0
        return area, area * 5 / 6, area * 5 / 6, 0.0, i22, i33, 0, 0, 0, 0, 0, 0, 0


class _MockRespCombo:
    def __init__(self, combos: list[str]) -> None:
        self._combos = combos

    def GetNameList(self) -> tuple[int, list[str], int]:
        return len(self._combos), list(self._combos), 0


class _MockResultsSetup:
    def __init__(self, all_combos: list[str]) -> None:
        self._all_combos = all_combos
        self.selected_combos: list[str] = list(all_combos)

    def DeselectAllCasesAndCombosForOutput(self) -> int:
        self.selected_combos.clear()
        return 0

    def SetComboSelectedForOutput(self, name: str, selected: bool) -> int:
        if name not in self._all_combos:
            return 1
        if selected and name not in self.selected_combos:
            self.selected_combos.append(name)
        elif not selected and name in self.selected_combos:
            self.selected_combos.remove(name)
        return 0


class _MockResults:
    def __init__(self, columns: dict[str, _MockColumnSpec], all_combos: list[str]) -> None:
        self.Setup = _MockResultsSetup(all_combos)
        self._cols = columns

    def FrameForce(self, name: str, item_type_elm: int) -> tuple:
        if name not in self._cols:
            return 0, [], [], [], [], [], [], [], [], [], [], [], [], [], 1
        c = self._cols[name]
        dz = abs(c.pt2[3] - c.pt1[3])
        dx = c.pt2[1] - c.pt1[1]
        dy = c.pt2[2] - c.pt1[2]
        length = (dx * dx + dy * dy + dz * dz) ** 0.5
        mid = length / 2.0

        obj: list[str] = []
        obj_sta: list[float] = []
        elm: list[str] = []
        elm_sta: list[float] = []
        load_case: list[str] = []
        step_type: list[str] = []
        step_num: list[float] = []
        p: list[float] = []
        v2: list[float] = []
        v3: list[float] = []
        t: list[float] = []
        m2: list[float] = []
        m3: list[float] = []

        for idx, combo in enumerate(self.Setup.selected_combos):
            factor = 1.0 + 0.15 * idx
            for sta in (0.0, mid, length):
                obj.append(name)
                obj_sta.append(sta)
                elm.append(f"{name}-1")
                elm_sta.append(sta)
                load_case.append(combo)
                step_type.append("Max" if "ENV" in combo.upper() else "")
                step_num.append(0.0)
                # Bottom has slightly higher axial load due to self-weight
                p_val = -1450.0 * factor if sta == 0.0 else -1400.0 * factor
                p.append(p_val)
                v2.append(45.0 * factor)
                v3.append(-22.5 * factor)
                t.append(3.2 * factor)
                m2.append(-35.0 * factor if sta == 0.0 else 48.0 * factor)
                m3.append(85.0 * factor if sta == 0.0 else -110.0 * factor)

        return (
            len(obj),
            obj,
            obj_sta,
            elm,
            elm_sta,
            load_case,
            step_type,
            step_num,
            p,
            v2,
            v3,
            t,
            m2,
            m3,
            0,
        )


class MockSapModel:
    """In-memory mock of ETABS SapModel (v21.2.0) for demo and automated testing."""

    def __init__(self, version_str: str = "21.2.0", version_num: float = 21.2) -> None:
        self._version_str = version_str
        self._version_num = version_num
        self._units = int(ETABSUnits.KN_M_C)
        self._locked = True
        self._combos = ["UDCon1 (1.4D)", "UDCon2 (1.2D+1.6L)", "UDCon3 (1.2D+1.0L+1.0Ex)", "ENV_DESIGN"]

        cols = [
            _MockColumnSpec(
                unique_name="42",
                label="C1",
                story="Story1",
                pt1=("101", 6.0, 6.0, 0.0),
                pt2=("201", 6.0, 6.0, 4.0),
                section="COL_500x500",
                shape_type=8,
                material="C40/50",
                t3=0.50,
                t2=0.50,
                ang=0.0,
                orientation=1,
            ),
            _MockColumnSpec(
                unique_name="43",
                label="C2",
                story="Story2",
                # Intentionally modeled top-to-bottom to test orientation normalization
                pt1=("302", 12.0, 6.0, 7.5),
                pt2=("202", 12.0, 6.0, 4.0),
                section="COL_D600",
                shape_type=9,
                material="C40/50",
                t3=0.60,
                t2=0.60,
                ang=90.0,
                orientation=1,
            ),
            _MockColumnSpec(
                unique_name="99",
                label="B1",
                story="Story1",
                pt1=("201", 6.0, 6.0, 4.0),
                pt2=("202", 12.0, 6.0, 4.0),
                section="BM_300x600",
                shape_type=8,
                material="C30/37",
                t3=0.60,
                t2=0.30,
                ang=0.0,
                orientation=2,  # Beam - should be filtered out by default
            ),
        ]
        self._columns = {c.unique_name: c for c in cols}
        coords: dict[str, tuple[float, float, float]] = {}
        for c in cols:
            coords[c.pt1[0]] = (c.pt1[1], c.pt1[2], c.pt1[3])
            coords[c.pt2[0]] = (c.pt2[1], c.pt2[2], c.pt2[3])

        self.SelectObj = _MockSelectObj([(2, "42"), (2, "43"), (2, "99"), (1, "101")])
        self.PointObj = _MockPointObj(coords)
        self.FrameObj = _MockFrameObj(self._columns)
        self.PropFrame = _MockPropFrame(self._columns)
        self.RespCombo = _MockRespCombo(self._combos)
        self.Results = _MockResults(self._columns, self._combos)

    def GetVersion(self) -> tuple[str, float, int]:
        return self._version_str, self._version_num, 0

    def GetModelFilename(self, include_path: bool = True) -> str:
        return "C:\\Models\\SampleTower_v21.edb" if include_path else "SampleTower_v21.edb"

    def GetPresentUnits(self) -> int:
        return self._units

    def SetPresentUnits(self, units: int) -> int:
        self._units = int(units)
        return 0

    def GetModelIsLocked(self) -> bool:
        return self._locked
