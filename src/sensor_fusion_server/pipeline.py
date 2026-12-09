"""The processing pipeline: tracker -> fusion -> alerting.

STATUS: DEFERRED BY DESIGN. This module defines the *shape* of the server's
intelligence layer without implementing it. Every stage here is a stub with a
documented data contract. The algorithms land in Phase 7, built together with
a clear holistic vision rather than piecemeal.

------------------------------------------------------------------------------
Why deferred, and why together
------------------------------------------------------------------------------
Tracking, fusion, and alerting are one interdependent cluster, not three
separate features:

    candidates  ->  [TRACKER]  ->  tracks  ->  [FUSION]  ->  fused tracks
                                                                   |
                                                              [ALERTING]
                                                                   |
                                                                 alerts

You cannot sensibly define alerting until fusion exists (an alert is a
judgement about the fused picture); you cannot fuse until tracking produces
tracks to fuse; you cannot track until candidates flow. So they defer as a
unit and will be built in order.

The previous system's versions of these concepts are treated as inherited
baggage, NOT requirements:
  * old "track"  = the EDGE committed to object identity. We are moving the
                   cut point earlier: the edge will send candidates, and
                   association/tracking will happen server-side (better for
                   cross-sensor fusion, which loses information if each sensor
                   commits to tracks before fusion sees the evidence).
  * old "alert"  = an edge-flagged track that persisted N frames, with a crop
                   + DoG image. This is specific to the previous CV pipeline
                   and is NOT assumed to be what alerting should be in a
                   multi-sensor fusion system. Its definition is intentionally
                   left open until fusion exists.

------------------------------------------------------------------------------
The data contract (what flows between stages)
------------------------------------------------------------------------------
INPUT to the pipeline: per-source candidate detections. These already flow
through the system and accumulate in SensorState.recent_detections (a bounded
rolling window per source). A "candidate" is one detection in one frame:
bbox + score + optional class + optional edge-supplied track_id hint. The
server does NOT depend on the edge's track_id; it is a hint only.

SLOT 1 - TRACKER (per source)
  consumes: a source's recent candidate history (SensorState.recent_detections)
  produces: Tracks — candidates associated over time into persistent objects.
  algorithm (later): data association (gating + assignment), motion model
                     (e.g. Kalman prediction), track birth/death management.

SLOT 2 - FUSION (across sources)
  consumes: Tracks from all sources, in a common world frame (needs projection
            un-stubbed to supply world coordinates).
  produces: FusedTracks — one estimate per real-world object, combining
            evidence from multiple sensors, weighted by each sensor's
            reliability for that quantity (e.g. range from radar, class from
            camera).
  algorithm (later): track-to-track association by world proximity, state
                     combination, confidence fusion.

SLOT 3 - ALERTING (holistic)
  consumes: FusedTracks (+ criteria to be designed).
  produces: Alerts worth an operator's attention.
  DESIGN PENDING: what constitutes an alert in a fusion system is an open
                  question, to be decided when the fused picture exists.
                  alert_store.py is the persistence layer waiting for this.

------------------------------------------------------------------------------
Current behaviour
------------------------------------------------------------------------------
Until the slots are implemented, the server operates as a multi-sensor live
view and candidate conduit: it receives candidates, holds/buffers them per
source, and broadcasts them to viewers as raw per-frame detections. No
server-side tracking, fusion, or alerting occurs. The stubs below are the
prepared attachment points for when that changes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    # Imported only for type hints; avoids a hard dependency while stubbed.
    from .state import SensorState


# --- placeholder result types (shapes to be firmed up in Phase 7) ----------
# Kept as simple aliases for now so signatures are expressive without
# committing to a concrete model. These become real dataclasses when the
# algorithms are built.
Track = dict
FusedTrack = dict
Alert = dict


class Pipeline:
    """The deferred intelligence layer. Stub.

    Wired into the data path now so the attachment points exist, but every
    stage is a no-op that passes nothing downstream. Implementing a stage is a
    localized change here; nothing upstream (ingest, state) or downstream
    (broadcast) needs to move.
    """

    # ----- SLOT 1: tracking (per source) -----------------------------------

    def track(self, source: "SensorState") -> List[Track]:
        """Associate a source's recent candidates into tracks.

        STUB: returns no tracks. The candidate history is available at
        ``source.recent_detections`` when this is implemented.
        """
        return []

    # ----- SLOT 2: fusion (across sources) ---------------------------------

    def fuse(self, tracks_by_source: dict[str, List[Track]]) -> List[FusedTrack]:
        """Combine per-source tracks into unified cross-sensor fused tracks.

        STUB: returns no fused tracks. Requires projection (world coordinates)
        and real tracking upstream before this is meaningful.
        """
        return []

    # ----- SLOT 3: alerting (holistic) -------------------------------------

    def evaluate_alerts(self, fused: List[FusedTrack]) -> List[Alert]:
        """Decide which fused tracks warrant an operator alert.

        STUB: returns no alerts. The DEFINITION of an alert in a fusion system
        is intentionally undecided; see module docstring, SLOT 3.
        """
        return []