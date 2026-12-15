from __future__ import annotations
from typing import Dict, List, Literal, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field, PositiveFloat

Sigma = Dict[str, PositiveFloat]   # 1-sigma uncertainty, keyed by measurement name

class FrameHeader(BaseModel):
    model_config = ConfigDict(extra="ignore")
    source_id:    str = "default"
    type:         Literal["frame"]
    frame_id:     int                                = Field(ge=0)
    ts:           float
    orig_size:    Tuple[int, int]
    sent_size:    Tuple[int, int]
    payload_kind: Literal["jpeg_preview", "raw_u16"] = "jpeg_preview"

class Detection(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)
    track_id: Optional[str]                     = Field(default=None, alias="id")
    cls:      Optional[str]                     = Field(default=None, alias="class")
    bbox:     Tuple[float, float, float, float]
    score:    Optional[float]                   = Field(default=None, ge=0.0, le=1.0)


class DetectionMessage(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)
    source_id:  str                  = "default"
    type:       Literal["detection"]
    frame_id:   int
    ts:         float
    frame_size: Tuple[int, int]
    pan_deg:    Optional[float]      = None  # where the camera pointed, in its declared frame
    tilt_deg:   Optional[float]      = None
    hfov_deg:   Optional[float]      = None  # when zoomed: overrides the hello's
    vfov_deg:   Optional[float]      = None
    sigma:      Optional[Sigma]      = None  # of pan and tilt: overrides the hello's
    detections: List[Detection]

class Plot(BaseModel):
    model_config = ConfigDict(extra="ignore")
    range_m:          float           = Field(gt=0)
    azimuth_deg:      float
    elevation_deg:    Optional[float] = None
    radial_speed_mps: Optional[float] = None
    ts:               Optional[float] = None
    sigma:            Optional[Sigma] = None
    snr_db:           Optional[float] = None

class RadarPlotsMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    source_id: str                    = "default"
    type:      Literal["radar_plots"]
    ts:        float
    plots:     List[Plot]

class PoseMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    source_id:        str             = "default"
    type:             Literal["pose"]
    ts:               float
    lat_deg:          Optional[float] = Field(default=None, ge=-90, le=90)
    lon_deg:          Optional[float] = Field(default=None, ge=-180, le=180)
    alt_m:            Optional[float] = None
    heading_deg:      Optional[float] = None
    pitch_deg:        Optional[float] = None
    roll_deg:         Optional[float] = None
    velocity_ned_mps: Optional[Tuple[float, float, float]] = None
    sigma:            Optional[Sigma] = None
    source:           Optional[str]   = None

class ProcessorStats(BaseModel):
    model_config = ConfigDict(extra="ignore")
    fps_in:  Optional[float] = None
    fps_out: Optional[float] = None
    dropped: Optional[int]   = None
    name:    Optional[str]   = None

class CameraStatus(BaseModel):
    model_config = ConfigDict(extra="ignore")
    online:        Optional[bool]  = None
    heading_deg:   Optional[float] = None
    elevation_deg: Optional[float] = None

class StatusMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    source_id: str                      = "default"
    type:      Literal["status"]
    ts:        float
    processor: Optional[ProcessorStats] = None
    camera:    Optional[CameraStatus]   = None

class Mount(BaseModel):
    model_config = ConfigDict(extra="ignore")
    offset_m:  Tuple[float, float, float] = (0.0, 0.0, 0.0)  # forward, right, down
    yaw_deg:   float                      = 0.0
    pitch_deg: float                      = 0.0
    roll_deg:  float                      = 0.0

class SensorInfo(BaseModel):
    model_config = ConfigDict(extra="ignore")
    kind:            Optional[str]   = None  # e.g. "ir_camera", "radar"
    hardware_model:  Optional[str]   = None  # e.g. "atr_1280hd"
    frame_width_px:  Optional[int]   = None
    frame_height_px: Optional[int]   = None
    hfov_deg:        Optional[float] = None
    vfov_deg:        Optional[float] = None
    frame:           Optional[Literal["sensor", "level", "north"]] = None  # of its angles
    mount:           Optional[Mount] = None
    sigma:           Optional[Sigma] = None
    pose_source:     Optional[str]   = None  # source_id of its INS

class HelloMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")
    source_id: str                  = "default"
    type:      Literal["hello"]
    processor: Optional[str]        = None
    version:   Optional[str]        = None
    sensor:    Optional[SensorInfo] = None

class AlertHeader(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)
    source_id:             str                               = "default"
    type:                  Literal["alert"]
    ts:                    float
    track_id:              str          
    frame_id:              int
    track_length:          int                               = Field(ge=1)
    bbox:                  Tuple[float, float, float, float]
    score:                 Optional[float]                   = Field(default=None, ge=0.0, le=1.0)
    cls:                   Optional[str]                     = Field(default=None, alias="class")
    detection_area:        Optional[float]                   = None
    detection_probability: Optional[float]                   = None
    altitude:              Optional[float]                   = None
    target_size:           Optional[float]                   = None
    geolocation:           Optional[Tuple[float, float]]     = None # lat, lon
    crop_size:             Tuple[int, int]                   = (320, 256)
    dog_size:              Tuple[int, int]                   = (640, 512)

class CameraConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    lat: float           = 0.0          # default location
    lon: float           = 0.0
    alt_m: float         = 50.0
    heading_deg: float   = 0.0      
    elevation_deg: float = 18.6   
    roll_deg: float      = 0.0
    hfov_deg: float      = 44.0       
    vfov_deg: float      = 35.2
    frame_width_px: int  = 1280
    frame_height_px: int = 1024
    fov_range_m: float   = 5000.0

class TargetConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    expected_size_m: float = 2.5
    size_basis: Literal["width", "height", "diagonal", "max"] = "max"

class ServerConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    camera: CameraConfig = Field(default_factory=CameraConfig)
    target: TargetConfig = Field(default_factory=TargetConfig)