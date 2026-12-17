from __future__ import annotations
import logging
import time
from dataclasses import dataclass, field
from collections import deque
from typing import Deque, Optional

from .schemas import PoseMessage, SensorInfo

log = logging.getLogger(__name__)

@dataclass
class SensorState:
    source_id:         str
    info:              Optional[SensorInfo] = None
    latest_frame:      Optional[bytes]      = None
    latest_frame_meta: Optional[dict]       = None
    latest_detection:  Optional[dict]       = None
    latest_status:     Optional[dict]       = None
    recent_detections: Deque[dict]          = field(default_factory=lambda: deque(maxlen=1000))
    poses:             Deque[PoseMessage]   = field(default_factory=lambda: deque(maxlen=1000))  # INS history
    last_seen:         float                = field(default_factory=time.monotonic)  # server clock
    pose_seen:         Optional[float]      = None  # server clock, when the newest pose arrived

    @property
    def silent_s(self) -> float:
        """Seconds since this source last sent a valid message."""
        return time.monotonic() - self.last_seen

    def record_detection(self, detection_msg: dict) -> None:
        """Store a detection as the latest AND append to the rolling history
        buffer (bounded window for future server-side tracking)."""
        self.latest_detection = detection_msg
        self.recent_detections.append(detection_msg)


class StateStore:
    def __init__(self):                          # the constructor
        self._sources: dict[str, SensorState] = {}   # instance data lives on self

    def get(self, source_id: str) -> Optional[SensorState]:
        return self._sources.get(source_id)      # read from self's dict

    def all_sources(self) -> list[SensorState]:
        return list(self._sources.values())

    def get_or_create(self, source_id: str) -> Optional[SensorState]:
        if source_id not in self._sources:
            log.warning("data from unregistered source %r; auto-creating "
                                "(no hello seen)", source_id)
            self._sources[source_id] = SensorState(source_id=source_id)
        src = self._sources[source_id]
        src.last_seen = time.monotonic()
        return src

    def register(self, source_id: str, info: Optional[SensorInfo] = None) -> SensorState:
        if source_id not in self._sources:
            self._sources[source_id] = SensorState(source_id=source_id)
        state = self._sources[source_id]
        state.last_seen = time.monotonic()
        if info is not None:
            state.info = info
        return state