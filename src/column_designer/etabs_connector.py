"""Connection manager for running CSI ETABS instances (v19 through v24)."""

from __future__ import annotations

import platform
from typing import Any


class ETABSConnectionError(RuntimeError):
    """Raised when connecting to a running ETABS instance fails."""


class ETABSAPIError(RuntimeError):
    """Raised when a CSI ETABS OAPI call returns a non-zero status code."""


def check_ret(ret: int, context: str) -> None:
    """Validate CSI OAPI return code (0 indicates success)."""
    if ret != 0:
        raise ETABSAPIError(f"ETABS API call failed ({context}) with return code {ret}.")


def connect_to_running_etabs() -> tuple[Any, Any]:
    """Attach to an active running ETABS instance (v19-v24).

    Returns:
        Tuple of (etabs_object, sap_model).

    Raises:
        ETABSConnectionError: If not on Windows, comtypes is missing,
            or no running ETABS instance is found.
    """
    if platform.system() != "Windows":
        raise ETABSConnectionError(
            "Direct CSI ETABS COM connection requires Windows with ETABS (v19-v24) running. "
            "Use Mock/Demo mode on non-Windows systems."
        )

    try:
        import warnings
        import comtypes.client  # type: ignore[import-not-found]

        warnings.filterwarnings(
            "ignore",
            message=".*eHingeDistributionType_EqualSpacing.*",
            category=UserWarning,
        )
    except ImportError as exc:
        raise ETABSConnectionError(
            "The 'comtypes' package is required to connect to ETABS. "
            "Install it with: pip install comtypes"
        ) from exc

    etabs_object = None
    last_error: Exception | None = None

    # Method 1: Official CSI Helper (works across ETABS v19-v24)
    try:
        helper = comtypes.client.CreateObject("ETABSv1.Helper")
        try:
            import comtypes.gen.ETABSv1 as etabs_v1  # type: ignore[import-not-found]

            helper = helper.QueryInterface(etabs_v1.cHelper)
        except Exception:
            pass
        etabs_object = helper.GetObject("CSI.ETABS.API.ETABSObject")
    except Exception as exc:
        last_error = exc

    # Method 2: Direct COM Running Object Table lookup
    if etabs_object is None:
        try:
            etabs_object = comtypes.client.GetActiveObject("CSI.ETABS.API.ETABSObject")
        except Exception as exc:
            last_error = exc

    if etabs_object is None:
        detail = f"\n\nCOM details: {last_error}" if last_error else ""
        raise ETABSConnectionError(
            "Could not attach to a running ETABS instance (v19-v24).\n"
            "1. Ensure ETABS is open with a model loaded.\n"
            "2. Ensure ETABS and this Python terminal have the SAME privilege level "
            "(do not run one as Administrator and the other as a standard user)."
            f"{detail}"
        ) from last_error

    try:
        sap_model = etabs_object.SapModel
    except Exception as exc:
        raise ETABSConnectionError("Attached to ETABS, but failed to access SapModel.") from exc

    if sap_model is None:
        raise ETABSConnectionError("ETABS SapModel is None. Please open a model in ETABS.")

    return etabs_object, sap_model
