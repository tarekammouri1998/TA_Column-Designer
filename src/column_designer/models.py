"""Data models for ETABS column geometry and top/bottom design loads."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import IntEnum
from typing import Any


class ETABSUnits(IntEnum):
    """CSI ETABS eUnits enumeration."""

    LB_IN_F = 1
    LB_FT_F = 2
    KIP_IN_F = 3
    KIP_FT_F = 4
    KN_MM_C = 5
    KN_M_C = 6
    KGF_MM_C = 7
    KGF_M_C = 8
    N_MM_C = 9
    N_M_C = 10
    TON_MM_C = 11
    TON_M_C = 12
    KN_CM_C = 13
    KGF_CM_C = 14
    N_CM_C = 15
    TON_CM_C = 16

    @property
    def labels(self) -> tuple[str, str, str]:
        """Return (force_unit, length_unit, moment_unit)."""
        mapping = {
            ETABSUnits.LB_IN_F: ("lb", "in", "lb-in"),
            ETABSUnits.LB_FT_F: ("lb", "ft", "lb-ft"),
            ETABSUnits.KIP_IN_F: ("kip", "in", "kip-in"),
            ETABSUnits.KIP_FT_F: ("kip", "ft", "kip-ft"),
            ETABSUnits.KN_MM_C: ("kN", "mm", "kN-mm"),
            ETABSUnits.KN_M_C: ("kN", "m", "kN-m"),
            ETABSUnits.KGF_MM_C: ("kgf", "mm", "kgf-mm"),
            ETABSUnits.KGF_M_C: ("kgf", "m", "kgf-m"),
            ETABSUnits.N_MM_C: ("N", "mm", "N-mm"),
            ETABSUnits.N_M_C: ("N", "m", "N-m"),
            ETABSUnits.TON_MM_C: ("tonf", "mm", "tonf-mm"),
            ETABSUnits.TON_M_C: ("tonf", "m", "tonf-m"),
            ETABSUnits.KN_CM_C: ("kN", "cm", "kN-cm"),
            ETABSUnits.KGF_CM_C: ("kgf", "cm", "kgf-cm"),
            ETABSUnits.N_CM_C: ("N", "cm", "N-cm"),
            ETABSUnits.TON_CM_C: ("tonf", "cm", "tonf-cm"),
        }
        return mapping.get(self, ("Force", "Length", "Force-Length"))


@dataclass(frozen=True)
class Point3D:
    """3D coordinates of a joint in the ETABS model."""

    name: str
    x: float
    y: float
    z: float


@dataclass
class ColumnSection:
    """Frame section geometry and material properties."""

    name: str
    shape: str  # e.g., "Rectangular", "Circular", "I/Wide Flange", "Box", "Pipe", "Other"
    material: str = ""
    depth_t3: float | None = None  # Dimension along local 3 (or diameter for circular)
    width_t2: float | None = None  # Dimension along local 2
    area: float | None = None
    i22: float | None = None
    i33: float | None = None

    @property
    def dimensions_summary(self) -> str:
        if self.shape == "Circular" and self.depth_t3 is not None:
            return f"D = {self.depth_t3:.4g}"
        if self.depth_t3 is not None and self.width_t2 is not None:
            return f"{self.depth_t3:.4g} x {self.width_t2:.4g}"
        return "N/A"


@dataclass
class ColumnGeometry:
    """Geometry and orientation of a selected ETABS column."""

    unique_name: str
    label: str
    story: str
    bottom_point: Point3D
    top_point: Point3D
    length: float
    local_axis_angle: float
    section: ColumnSection
    reversed_orientation: bool = False  # True if Point1 was top and Point2 was bottom

    @property
    def bottom_elevation(self) -> float:
        return self.bottom_point.z

    @property
    def top_elevation(self) -> float:
        return self.top_point.z

    @property
    def height_dz(self) -> float:
        return self.top_point.z - self.bottom_point.z


@dataclass(frozen=True)
class StationForces:
    """Internal frame forces at a specific station (Top or Bottom) for one combo/step."""

    load_combo: str
    step_type: str
    step_num: float
    station: float
    end_location: str  # "Top" or "Bottom"
    p: float  # Axial force
    v2: float  # Shear along local 2
    v3: float  # Shear along local 3
    t: float  # Torsion
    m2: float  # Moment about local 2
    m3: float  # Moment about local 3


@dataclass
class ColumnData:
    """Complete extracted data for a single selected column."""

    geometry: ColumnGeometry
    top_loads: list[StationForces] = field(default_factory=list)
    bottom_loads: list[StationForces] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ETABSModelInfo:
    """Metadata about the connected ETABS instance and open model."""

    version_str: str
    version_number: float
    model_filename: str
    present_units: ETABSUnits
    is_locked: bool
    available_combos: list[str] = field(default_factory=list)

    @property
    def is_supported_version(self) -> bool:
        return 19.0 <= self.version_number < 25.0
