# ---------- Stage 1: builder ----------
FROM python:3.13-slim AS builder

WORKDIR /build

# Install build dependencies into a virtual environment we can copy later.
# A venv keeps everything in one directory that's easy to move to stage 2.
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy only the dependency definition first, so Docker caches the (slow)
# dependency install and only re-runs it when pyproject.toml changes —
# not on every code edit.
COPY pyproject.toml ./
COPY src/ ./src/

# Install the package and its dependencies into the venv.
RUN pip install --no-cache-dir .

# ---------- Stage 2: runtime ----------
FROM python:3.13-slim AS runtime

# Create a non-root user to run the app (security: don't run as root).
RUN useradd --create-home --uid 1000 appuser

# Copy the finished virtual environment from the builder stage.
# This is the whole point of multi-stage: we take the RESULT, not the tools.
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# A place for alert data, owned by the app user. Mount a volume here at runtime.
RUN mkdir -p /data && chown appuser /data
ENV C2_ALERTS_DIR=/data/alerts

WORKDIR /app
USER appuser

# Document the port the server listens on.
EXPOSE 8080

# How the container starts: run your package, same as `python -m sensor_fusion_server`.
CMD ["python", "-m", "sensor_fusion_server"]