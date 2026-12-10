"""Batas sinyal untuk rekaman yang konsisten sangat statis."""

from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field


class SignalPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    acceleration_std_g: float = Field(gt=0, le=0.1)
    gyro_std_dps: float = Field(gt=0, le=5)
    minimum_static_fraction: float = Field(ge=0.9, le=1)
    minimum_windows: int = Field(ge=60, le=720)
    static_label: Literal["Tidak Aktif"] | None = None


def static_windows(windows: pd.DataFrame, policy: SignalPolicy) -> np.ndarray:
    acc = np.linalg.norm(windows[["ax_std", "ay_std", "az_std"]], axis=1)
    gyro = np.linalg.norm(windows[["gx_std", "gy_std", "gz_std"]], axis=1)
    return (acc <= policy.acceleration_std_g) & (gyro <= policy.gyro_std_dps)


def static_fraction(windows: pd.DataFrame, policy: SignalPolicy) -> float:
    return float(static_windows(windows, policy).mean()) if not windows.empty else 0.0
