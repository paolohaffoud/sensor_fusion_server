# Backlog

Open work that is not a bug. Deferred by design and described elsewhere:
authentication, projection, tracking, fusion and alerting — see
`REBUILD_PLAN.md` and `pipeline.py`.

## Sensor picker in the viewer

The viewer shows one sensor: `?source=<id>`, else the first it hears from
(the server sends the freshest first). If that sensor goes silent it stays on
screen with the NO DATA banner. Wanted: see the sensors and switch between them.

## Forget silent sensors

The server keeps every sensor it has seen (last frame, up to 1000 detection
messages) until it restarts. Wanted: a rule for when a sensor counts as gone.
Fusion needs the same rule.

## Latest-per-sensor delivery to viewers

All sensors share one queue of `C2_VIEWER_QUEUE_MAX` (8) messages per viewer,
oldest dropped first, so a slow viewer loses messages unevenly across sensors.
Wanted: keep only the latest message per sensor and type.

## Clock drift watch

Fusion relies on each sensor's `ts` (capture time, clocks synced externally).
Wanted: compare `ts` with the server's receive time per sensor and report the
difference, to reveal a sensor whose clock has drifted.
