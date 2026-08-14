# Phase 6 — Docker / Portability — COMPLETE (core)

Append to / file alongside REBUILD_PLAN.md. Completed after Phase 5.

## Decision: standard clean Docker, skip premature hardening

Researched 2026 best practices. Adopted the genuinely-useful, low-cost shape;
deferred the production-hardening that would be over-engineering for this
stage:
- DID: multi-stage build, python:3.13-slim base (matches dev), non-root user,
  .dockerignore, EXPOSE + CMD, env-driven config + /data volume seam.
- SKIPPED (premature): distroless base, uv installer, SBOMs, Kubernetes, CI
  build pipelines. Can layer on later if/when needed (same deferral discipline
  used throughout).

## What was built (project root)

- **.dockerignore** — excludes venv, .git, caches, recordings/captures/
  alerts_data, *.md, the Docker files themselves. Keeps the build context and
  final image lean; prevents copying the (platform-specific) Mac venv.
- **Dockerfile** — two stages:
  - builder: python:3.13-slim, make venv at /opt/venv, COPY pyproject.toml
    then src/ (split so dep install caches), pip install .
  - runtime: python:3.13-slim (MUST match builder — a version mismatch was
    caught and fixed), non-root appuser (uid 1000), COPY --from=builder the
    /opt/venv (result only, not build tools), mkdir /data + chown,
    C2_ALERTS_DIR=/data/alerts, EXPOSE 8080, CMD python -m c2_sea_skimming.

## Two real bugs Docker exposed and fixed (packaging correctness)

1. **README in .dockerignore vs COPY** — Dockerfile copied README.md but
   *.md excluded it. pyproject has no readme field, so dropped README from the
   COPY line. (Option A.)
2. **web/ not packaged** — THE important one. setuptools includes .py files
   but NOT data files (.html/.js) unless told. So the installed package was
   missing the entire front-end; server crashed at StaticFiles mount. Fixed in
   pyproject.toml:
       [tool.setuptools]
       include-package-data = true
       [tool.setuptools.package-data]
       c2_sea_skimming = ["web/**/*"]
   This isn't Docker-specific — ANY pip install of the package would have
   missed the front-end. Docker forced the packaging to actually be correct;
   the package is now genuinely self-contained.

## Verified: container == venv

Built (docker build -t c2-sea-skimming .), ran
(docker run --rm -p 8080:8080 c2-sea-skimming). Server started clean inside the
container, served page + all 4 JS files (200), viewer connected. Fast-mode
replay of session1.c2rec through the containerized server logged IDENTICALLY
to the venv version: hello source 'default', 3 alerts ignored, "connection
closed — 1211 binary, 1299 text". Behaviorally identical, clean Linux install.

Requests arrive from 192.168.65.1 (Docker's internal net) via the -p 8080:8080
port mapping — container isolated but reachable.

## Learnings

- Docker Desktop = the background engine (must be running); you drive it via
  `docker` CLI, not the app window. `docker info` checks the engine is up.
- Build from project root (the `.` = build context; Dockerfile + files found
  there).
- Multi-stage: build stage has the toolchain, runtime copies only the result
  (the venv) → small image, less attack surface.
- Build/runtime base images MUST match versions.
- -p HOST:CONTAINER maps a port in; without it the container's server is
  unreachable. Non-root can't bind <1024 (8080 is fine).
- setuptools needs package-data + include-package-data to bundle non-.py files.

## Optional remaining polish (not done)

- docker-compose.yml for one-command run with a mounted /data volume (so alert
  data persists outside the container). Convenience, not essential.
- ARM base image variant for Jetson deployment (later, when targeting it).

## Verdict

The system is PORTABLE: one image, runs identically anywhere Docker exists
(Mac now, Linux server, Jetson with ARM base later). Packaging is now correct
and self-contained. Phase 6 core complete.
