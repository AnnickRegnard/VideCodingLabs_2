# API image: FastAPI app + services/ + tests/.
# Base pinned to Python 3.11 on Debian 12 "bookworm" for reproducible builds (Ex 9, #13).
# Not Alpine: numpy/scipy/PyWavelets/Pillow on musl would mean source builds (Ex 9, #6 rejected).
#
# Bonus: multi-stage build. The builder installs the wheels into /install; the
# runtime stage copies only those packages and the app code. Tests stay in the
# image so `docker compose run api pytest` still works (the reason Ex 9 #5
# rejected a test/runtime split).

# ---------- builder: install dependencies into /install ----------
FROM python:3.11-slim-bookworm AS builder

COPY requirements.txt .
# --no-compile: no .pyc files in the image (PYTHONDONTWRITEBYTECODE is set at
# runtime anyway). The test suites that numpy/scipy/... ship inside their
# packages are deleted: they are never run here and are tens of MB.
RUN pip install --no-cache-dir --no-compile --prefix=/install -r requirements.txt \
    && find /install -depth -type d -name tests -path "*site-packages/*/tests" \
       -not -path "*/_pytest/*" -exec rm -rf {} +

# ---------- runtime ----------
FROM python:3.11-slim-bookworm

# Set environment variables to prevent Python from writing .pyc files
# and to ensure output is sent straight to terminal without buffering
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
# Add /app to PYTHONPATH so modules can be imported from anywhere
ENV PYTHONPATH=/app

# Unprivileged user (Ex 9, #7). UID/GID 1000 must match Dockerfile.ffmpeg so both
# containers can create and delete each other's files in the shared /data volume.
# /data is owned by that user so a fresh named volume inherits the ownership.
RUN groupadd --gid 1000 app \
    && useradd --uid 1000 --gid app --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /app /data \
    && chown app:app /app /data

# Only the installed packages from the builder (no pip cache, no build files)
COPY --from=builder /install /usr/local

# Set working directory inside the container
WORKDIR /app

# Copy the application code, services, and tests (Ex 7).
# Owned by the app user because pytest writes .coverage and .pytest_cache into /app.
COPY --chown=app:app app/ ./app/
COPY --chown=app:app services/ ./services/
COPY --chown=app:app tests/ ./tests/
# The FFmpeg worker script is only copied so tests/test_security.py can test
# its handlers; the API never runs it (Ex 10)
COPY --chown=app:app ffmpeg_worker.py ./

# Drop root privileges for the running service (Ex 9, #7)
USER app

# Expose the port the app runs on
EXPOSE 8000

# Start the FastAPI application with Uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
