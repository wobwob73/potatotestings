"""Mission file schema. See docs/mission-protocol.md for the wire format."""
from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Annotated, Literal, Union

import yaml
from pydantic import BaseModel, Field, model_validator


class TapProtocol(str, Enum):
    MAVLINK = "mavlink"
    CRSF = "crsf"
    NMEA_UBX = "nmea_ubx"
    RAW = "raw"


class UartTap(BaseModel):
    name: str = Field(pattern=r"^[a-z0-9_]{1,32}$")
    device: str
    baud: int
    protocol: TapProtocol
    description: str = ""


class Detector(BaseModel):
    model: str
    slope_mv_per_db: float
    intercept_dbm: float


class RfPower(BaseModel):
    enabled: bool
    device: Literal["ads1115"] = "ads1115"
    i2c_bus: int = 1
    i2c_addr: int = 0x48
    channel: int = Field(ge=0, le=3)
    sample_hz: int = Field(ge=1, le=860)
    detector: Detector


class IqCaptureStep(BaseModel):
    mode: Literal["iq_capture"]
    center_hz: int
    sample_rate: int
    bandwidth: int
    lna_gain: int = 16
    vga_gain: int = 20
    duration_s: float


class SweepStep(BaseModel):
    mode: Literal["sweep"]
    start_hz: int
    stop_hz: int
    step_hz: int
    dwell_us: int = 5000
    passes: int = 1

    @model_validator(mode="after")
    def _check_range(self) -> "SweepStep":
        if self.stop_hz <= self.start_hz:
            raise ValueError("sweep stop_hz must exceed start_hz")
        return self


SdrStep = Annotated[Union[IqCaptureStep, SweepStep], Field(discriminator="mode")]


class Sdr(BaseModel):
    enabled: bool
    driver: Literal["hackrf", "rtlsdr", "airspy"] = "hackrf"
    plan: list[SdrStep] = Field(default_factory=list)


class TimeSync(BaseModel):
    pps_gpio: int = 18
    prefer_gps_time: bool = True


class Storage(BaseModel):
    base_dir: str
    min_free_gb: int = 4


class MissionMeta(BaseModel):
    id: str = Field(pattern=r"^[A-Za-z0-9._-]{1,64}$")
    notes: str = ""


class Mission(BaseModel):
    model_config = {"extra": "forbid"}

    schema_version: Literal[1]
    mission: MissionMeta
    storage: Storage
    uart_taps: list[UartTap] = Field(default_factory=list)
    rf_power: RfPower
    sdr: Sdr
    time_sync: TimeSync


def load(path: str | Path) -> Mission:
    raw = yaml.safe_load(Path(path).read_text())
    return Mission.model_validate(raw)
