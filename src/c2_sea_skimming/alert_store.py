"""File-based alert storage for the C2 server.

Persists alert records as JSON metadata plus stored artifact files. Port of
the original ``alerts.py`` with these deliberate changes:

  1. NO drawing / rendering here. The original generated a path-overlay image
     at completion (hand-painting numpy pixels — the code that stalled the
     server for minutes in Phase 0). Removed entirely. Storage keeps only the
     *ingredients* a renderer needs; overlay rendering is deferred to the
     viewer (Phase 5).
  2. Metadata is written on meaningful events (create / complete), not on
     every detection frame.
  3. Records carry ``source_id`` (multi-sensor) and ``source_frame_size``.
  4. IMAGES ARE GENERALISED. Instead of two fixed fields (crop, DoG), an
     alert holds a list of typed ``AlertArtifact``s. Each artifact
     self-describes its role (``kind``), storage location (``path``), format
     (``media_type``), and free-form ``metadata`` (dimensions, dtype, bands…).
     This lets the record accommodate a different number/kind of artifacts
     without a schema change — e.g. one image, three images, a raw 16-bit
     data cube, a radar snapshot, or none — as processing or platform
     changes. Convenience accessors (``get_artifact`` / ``crop`` / ``dog``)
     keep positional-free lookup ergonomic.

This module is "dumb" storage: it knows how to read and write alert records,
nothing about when an alert should fire. That decision logic lives in
tracks.py.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, asdict, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger(__name__)


@dataclass
class AlertArtifact:
    """One stored file attached to an alert, self-describing.

    kind        role of the artifact, e.g. "crop", "dog", "raw_u16", "cube".
                Consumers look artifacts up by kind, never by position.
    path        storage location, relative to the store's storage_dir.
    media_type  how to interpret the bytes, e.g. "image/jpeg" or
                "application/octet-stream" for raw scientific data.
    metadata    free-form per-artifact detail (width/height, dtype, bands…).
                Deliberately unstructured so new artifact types need no
                schema change.
    """
    kind: str
    path: str
    media_type: str = "image/jpeg"
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DetectionFrame:
    frame_id: int
    timestamp: float
    bbox: Tuple[float, float, float, float]
    score: Optional[float] = None
    detection_area: Optional[float] = None
    detection_probability: Optional[float] = None
    geolocation: Optional[Tuple[float, float]] = None
    altitude: Optional[float] = None
    target_size: Optional[float] = None


@dataclass
class AlertRecord:
    alert_id: str
    track_id: str
    source_id: str
    start_timestamp: float
    end_timestamp: Optional[float]
    alert_timestamp: float
    trigger_frame_id: int
    track_length: int
    target_class: Optional[str]
    final_bbox: Tuple[float, float, float, float]
    final_score: Optional[float]
    start_geolocation: Optional[Tuple[float, float]]
    end_geolocation: Optional[Tuple[float, float]]
    start_altitude: Optional[float]
    end_altitude: Optional[float]
    # Source coordinate space of the bboxes, so a renderer can scale the path
    # onto an image artifact. (width, height) or None if unknown.
    source_frame_size: Optional[Tuple[int, int]] = None
    artifacts: List[AlertArtifact] = field(default_factory=list)
    detection_frames: List[DetectionFrame] = field(default_factory=list)
    is_completed: bool = False

    # ---- convenience accessors (positional-free artifact lookup) ---------

    def get_artifact(self, kind: str) -> Optional[AlertArtifact]:
        """First artifact of the given kind, or None."""
        for a in self.artifacts:
            if a.kind == kind:
                return a
        return None

    def crop(self) -> Optional[AlertArtifact]:
        return self.get_artifact("crop")

    def dog(self) -> Optional[AlertArtifact]:
        return self.get_artifact("dog")


class AlertStore:

    def __init__(self, storage_dir: Path) -> None:
        self.storage_dir = Path(storage_dir)
        self.images_dir = self.storage_dir / "images"
        self.metadata_file = self.storage_dir / "alerts_metadata.json"

        self.images_dir.mkdir(parents=True, exist_ok=True)

        self._alerts: Dict[str, AlertRecord] = {}
        self._load_metadata()

    # ---------- persistence ------------------------------------------------

    def _load_metadata(self) -> None:
        if not self.metadata_file.exists():
            return
        try:
            data = json.loads(self.metadata_file.read_text(encoding="utf-8"))
            for alert_id, adata in data.items():
                adata["artifacts"] = [
                    AlertArtifact(**a) for a in adata.get("artifacts", [])
                ]
                adata["detection_frames"] = [
                    DetectionFrame(**f) for f in adata.get("detection_frames", [])
                ]
                self._alerts[alert_id] = AlertRecord(**adata)
            log.info("loaded %d alerts from metadata", len(self._alerts))
        except Exception as exc:
            log.error("failed to load alerts metadata: %s", exc)
            self._alerts = {}

    def save(self) -> None:
        try:
            data = {aid: asdict(a) for aid, a in self._alerts.items()}
            tmp = self.metadata_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
            tmp.replace(self.metadata_file)
        except Exception as exc:
            log.error("failed to save alerts metadata: %s", exc)

    # ---------- create / update -------------------------------------------

    def create_alert(
        self,
        track_id: str,
        source_id: str,
        alert_timestamp: float,
        trigger_frame_id: int,
        track_length: int,
        bbox: Tuple[float, float, float, float],
        score: Optional[float] = None,
        target_class: Optional[str] = None,
        geolocation: Optional[Tuple[float, float]] = None,
        altitude: Optional[float] = None,
        source_frame_size: Optional[Tuple[int, int]] = None,
        artifacts: Optional[List[Tuple[str, bytes, str, Dict[str, Any]]]] = None,
    ) -> str:

        dt = datetime.fromtimestamp(alert_timestamp, tz=timezone.utc)
        base_id = f"alert_{source_id}_{track_id}_{dt.strftime('%Y%m%d_%H%M%S')}"
        alert_id = base_id
        counter = 1
        while alert_id in self._alerts:
            alert_id = f"{base_id}_{counter}"
            counter += 1

        stored: List[AlertArtifact] = []
        for kind, data, media_type, metadata in (artifacts or []):
            ext = _ext_for(media_type)
            rel = f"images/{alert_id}_{kind}{ext}"
            (self.storage_dir / rel).write_bytes(data)
            stored.append(AlertArtifact(kind=kind, path=rel,
                                        media_type=media_type,
                                        metadata=dict(metadata or {})))

        self._alerts[alert_id] = AlertRecord(
            alert_id=alert_id,
            track_id=track_id,
            source_id=source_id,
            start_timestamp=alert_timestamp,
            end_timestamp=None,
            alert_timestamp=alert_timestamp,
            trigger_frame_id=trigger_frame_id,
            track_length=track_length,
            target_class=target_class,
            final_bbox=bbox,
            final_score=score,
            start_geolocation=geolocation,
            end_geolocation=geolocation,
            start_altitude=altitude,
            end_altitude=altitude,
            source_frame_size=source_frame_size,
            artifacts=stored,
        )
        self.save()  # flush on create, not per frame
        log.info("created alert %s for track %s (%d artifacts)",
                 alert_id, track_id, len(stored))
        return alert_id

    def add_detection_frame(self, alert_id: str, frame: DetectionFrame) -> bool:
        alert = self._alerts.get(alert_id)
        if alert is None:
            log.warning("add_detection_frame: unknown alert %s", alert_id)
            return False

        alert.detection_frames.append(frame)
        if frame.timestamp < alert.start_timestamp:
            alert.start_timestamp = frame.timestamp
            alert.start_geolocation = frame.geolocation
            alert.start_altitude = frame.altitude
        if alert.end_timestamp is None or frame.timestamp > alert.end_timestamp:
            alert.end_timestamp = frame.timestamp
            alert.end_geolocation = frame.geolocation
            alert.end_altitude = frame.altitude
            alert.final_bbox = frame.bbox
            alert.final_score = frame.score
        return True

    def complete_alert(self, alert_id: str) -> bool:
        alert = self._alerts.get(alert_id)
        if alert is None:
            log.warning("complete_alert: unknown alert %s", alert_id)
            return False
        alert.is_completed = True
        self.save()
        log.info("completed alert %s", alert_id)
        return True

    # ---------- read -------------------------------------------------------

    def get_alert(self, alert_id: str) -> Optional[AlertRecord]:
        return self._alerts.get(alert_id)

    def get_all_alerts(self) -> List[AlertRecord]:
        return sorted(self._alerts.values(), key=lambda a: a.alert_timestamp, reverse=True)

    def get_image_data(self, rel_path: str) -> Optional[bytes]:
        """Read the raw bytes of a stored artifact by its relative path."""
        try:
            p = self.storage_dir / rel_path
            if p.exists():
                return p.read_bytes()
        except Exception as exc:
            log.error("failed to read artifact %s: %s", rel_path, exc)
        return None

    def get_alerts_summary(self) -> Dict:
        alerts = list(self._alerts.values())
        if not alerts:
            return {"total_alerts": 0, "completed_alerts": 0, "active_alerts": 0,
                    "latest_alert": None, "total_tracks": 0}
        completed = sum(1 for a in alerts if a.is_completed)
        latest = max(alerts, key=lambda a: a.alert_timestamp)
        return {
            "total_alerts": len(alerts),
            "completed_alerts": completed,
            "active_alerts": len(alerts) - completed,
            "latest_alert": {
                "alert_id": latest.alert_id,
                "track_id": latest.track_id,
                "source_id": latest.source_id,
                "timestamp": latest.alert_timestamp,
                "target_class": latest.target_class,
            },
            "total_tracks": len({a.track_id for a in alerts}),
        }


# ---------- module helpers ------------------------------------------------

_EXT_BY_MEDIA_TYPE = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "application/octet-stream": ".bin",
}


def _ext_for(media_type: str) -> str:
    """File extension for a media type, defaulting to .bin."""
    return _EXT_BY_MEDIA_TYPE.get(media_type, ".bin")