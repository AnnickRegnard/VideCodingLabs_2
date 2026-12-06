# JPEG as a Service (Practice 1)

A containerized FastAPI microservice for JPEG/JPEG2000 image processing, built as part of the Video Coding course (Practice 1: "Ship it! JPEG as a Service").

## Project Overview

This service provides a REST API for image processing operations using JPEG and JPEG2000 codecs. It consists of two Docker containers communicating over a shared volume and HTTP:

- **API Container (`practice1-api`)**: FastAPI application exposing 6 endpoints on port 8000
- **FFmpeg Container (`practice1-ffmpeg`)**: Lightweight HTTP worker running `ffmpeg_worker.py` on internal port 8080. It offers a fixed set of operations (resize, chroma, JPEG / JPEG2000 encode, PSNR+SSIM) on files in the shared volume; it never runs arbitrary FFmpeg arguments (see [Security hardening](#security-hardening-exercise-10))

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check - returns `{"status": "ok"}` |
| `/color/rgb-to-yuv` | POST | Convert RGB pixel(s) to YUV (BT.601) |
| `/image/resize` | POST | Downscale uploaded image by factor (via FFmpeg or Pillow fallback) |
| `/image/chroma` | POST | Apply chroma subsampling (4:4:4, 4:2:2, 4:2:0) to uploaded image |
| `/jpeg/encode` | POST | Mini-JPEG encode: grayscale → DCT → quantization → zigzag → RLE, returns size/PSNR |
| `/battle` | POST | JPEG vs JPEG2000 compression battle at target file size, returns PSNR/SSIM comparison |

---

## Architecture Diagram (Mermaid)

```mermaid
flowchart TD
    Client[("Client<br/>(curl / Swagger UI)")]

    subgraph DockerHost["Docker Host"]
        subgraph Network["Bridge Network: practice1-network"]
            API[["API Container<br/>practice1-api<br/>FastAPI :8000 (uvicorn)<br/>user app (UID 1000)<br/>healthcheck GET /health<br/>1.5 GB · 2 CPU · 256 pids"]]
            FFMPEG[["FFmpeg Container<br/>practice1-ffmpeg<br/>ffmpeg_worker.py :8080 (internal only)<br/>user app (UID 1000)<br/>healthcheck GET /health<br/>2 GB · 2 CPU · 512 pids"]]
        end

        Volume[("Shared Volume<br/>shared_data<br/>mount: /data")]
    end

    Client -->|HTTP 127.0.0.1:8000| API
    API -->|HTTP :8080<br/>POST /resize, /chroma,<br/>/encode/jpeg, /encode/jpeg2000, /metrics| FFMPEG
    API -.->|starts after ffmpeg is healthy| FFMPEG
    API -->|Read/Write files| Volume
    FFMPEG -->|Read/Write files| Volume

    style API fill:#e1f5fe,stroke:#01579b,stroke-width:2px
    style FFMPEG fill:#fff3e0,stroke:#e65100,stroke-width:2px
    style Volume fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px
    style Network fill:#f3e5f5,stroke:#6a1b9a,stroke-width:1px,stroke-dasharray: 5 5
```

### Data Flow

1. **Client** sends HTTP request to **API** (port 8000)
2. **API** processes request:
   - For `/color`, `/jpeg/encode`: pure Python (no FFmpeg needed)
   - For `/image/resize`, `/image/chroma`, `/battle`: saves input to `/data`, calls **FFmpeg Worker** via HTTP
     (`/battle` uses `/encode/jpeg`, `/encode/jpeg2000` and `/metrics`; every battle names its files `battle_<uuid>_…`)
3. **FFmpeg Worker** validates the file names and numbers, builds the FFmpeg command itself and runs it on files in `/data`
4. **API** reads result from `/data`, returns to **Client**
5. Temporary files cleaned up automatically after each request

---

## Repository Structure

```
.
├── .github/workflows/tests.yml   # CI (bonus): compose build + pytest, coverage >= 70 %
├── app/                          # FastAPI application
│   ├── __init__.py
│   ├── main.py                   # App factory, router registration, body-size middleware
│   ├── schemas.py                # Pydantic request/response models
│   ├── limits.py                 # Upload / pixel / body limits, image-job slots (Ex 10)
│   ├── errors.py                 # Generic client-facing errors (Ex 10)
│   └── routers/                  # API endpoint modules
│       ├── __init__.py
│       ├── color.py              # POST /color/rgb-to-yuv
│       ├── image.py              # POST /image/resize, /image/chroma
│       ├── jpeg.py               # POST /jpeg/encode
│       └── battle.py             # POST /battle
├── services/                     # Core business logic (S1 migrated + new)
│   ├── __init__.py               # Exports all service classes
│   ├── color.py                  # ColorTranslator (RGB↔YUV, zigzag, RLE)
│   ├── dct.py                    # QY table, DCTQuantization
│   ├── huffman.py                # Node, build_huffman_tree, generate_huffman_codes
│   ├── mini_jpeg.py              # MiniJPEG, psnr
│   ├── dwt.py                    # DWT, ffmpeg_metric
│   └── ffmpeg_client.py          # FFmpegClient (HTTP client + local fallback)
├── tests/                        # Test suite (192 tests)
│   ├── test_s1.py                # 32 unit tests for services/ modules
│   ├── test_endpoints.py         # 41 API endpoint tests (TestClient)
│   └── test_security.py          # 119 regression tests for the Ex 10 attacks
├── attacks/
│   └── run_attacks.py            # Ex 10: runs all 32 attacks, prints the verdict table
├── docs/
│   ├── screenshots/              # Swagger UI, endpoint and coverage screenshots
│   ├── image_sizes_*.txt         # Ex 9 / bonus `docker images` output
│   ├── attacks_before.txt        # Ex 10 attack report before the fixes (+ _logs)
│   └── attacks_after.txt         # Ex 10 attack report after the fixes
├── s1_scripts/                   # Legacy S1 exercise scripts (ex3–ex9)
├── images/                       # Test images (amazonas*.jpg; generated .yuv files are git-ignored)
├── docker-compose.yml            # Two services, healthchecks, resource limits
├── Dockerfile                    # API container (multi-stage, python:3.11-slim-bookworm, non-root)
├── Dockerfile.ffmpeg             # FFmpeg container (debian:bookworm-slim, non-root)
├── ffmpeg_worker.py              # HTTP worker for FFmpeg container
├── requirements.txt              # Pinned API + test dependencies (installed in the image)
├── requirements-s1.txt           # Extra deps for legacy S1 scripts only (matplotlib, humanize)
├── PROMPTS.md                    # Exercise prompts & verification logs
├── AI_REVIEW.md                  # Ex 9: AI infrastructure review, image sizes
├── AI_ATTACKS.md                 # Ex 10: attacks, fixes, commit links
├── .dockerignore
├── .gitignore
└── README.md                     # This file
```

---

## Quickstart

### Prerequisites

- Docker & Docker Compose v2+
- (Optional) Python 3.11+ for local development

### 1. Build and Start

```bash
# Build images and start both containers
docker compose up --build -d

# Check logs
docker compose logs -f

# Verify containers are healthy
docker compose ps
```

Expected output:
```
NAME                IMAGE                    STATUS          PORTS
practice1-api       videcodinglabs_2-api     Up (healthy)    127.0.0.1:8000->8000/tcp
practice1-ffmpeg    videcodinglabs_2-ffmpeg  Up (healthy)    8080/tcp
```

### 2. Access Swagger UI

Open http://localhost:8000/docs in your browser to explore and test all endpoints interactively.

### 3. Run Tests Inside Docker

```bash
# Run full test suite with coverage inside the API container
docker compose run --rm api pytest --cov=app --cov=services --cov-report=term-missing -v

# Run only service unit tests
docker compose run --rm api pytest tests/test_s1.py -v

# Run only API endpoint tests
docker compose run --rm api pytest tests/test_endpoints.py -v

# Run only the security regression tests (Ex 10)
docker compose run --rm api pytest tests/test_security.py -v
```

Current result: **192 passed, total coverage 88 %** (`--cov=app --cov=services`).

### 4. Stop and Clean Up

```bash
# Stop containers
docker compose down

# Stop and remove volumes (clears shared /data)
docker compose down -v
```

---

## API Usage (curl Examples)

All examples assume the service is running at `http://localhost:8000`.

### Health Check

```bash
curl -X GET http://localhost:8000/health
# Response: {"status": "ok"}
```

### Color Conversion: RGB → YUV

```bash
# Single pixel
curl -X POST http://localhost:8000/color/rgb-to-yuv \
  -H "Content-Type: application/json" \
  -d '{"pixels": [{"r": 255, "g": 128, "b": 0}]}'
# Response: {"pixels": [{"y": 146, "u": 53, "v": 193}]}

# Multiple pixels
curl -X POST http://localhost:8000/color/rgb-to-yuv \
  -H "Content-Type: application/json" \
  -d '{"pixels": [{"r": 255, "g": 0, "b": 0}, {"r": 0, "g": 255, "b": 0}, {"r": 0, "g": 0, "b": 255}]}'
```

### Image Resize (Downscale)

Parameters such as `scale`, `subsampling`, `quality_factor` and
`target_size_bytes` are **query parameters** (`?name=value`); only the image is
sent as a form field. Sent with `-F` they are ignored (default used) or, for
`target_size_bytes`, rejected with 422.

```bash
# Downscale by factor of 2 (returns PNG): 2337x1506 -> 1168x753
curl -X POST "http://localhost:8000/image/resize?scale=2" \
  -F "file=@images/amazonas.jpg" \
  --output resized.png

# Downscale by factor of 4: 2337x1506 -> 584x376
curl -X POST "http://localhost:8000/image/resize?scale=4" \
  -F "file=@images/amazonas.jpg" \
  --output resized_4x.png
```

### Chroma Subsampling

Known limitation (found in Ex 10): through the FFmpeg worker the three modes currently return the same image, because the output is PNG and PNG cannot store YUV, so ffmpeg converts back to RGB before any subsampling happens. See [AI_ATTACKS.md](AI_ATTACKS.md#known-limitations--future-work).

```bash
# 4:2:0 (default)
curl -X POST "http://localhost:8000/image/chroma?subsampling=4:2:0" \
  -F "file=@images/amazonas.jpg" \
  --output chroma_420.png

# 4:2:2
curl -X POST "http://localhost:8000/image/chroma?subsampling=4:2:2" \
  -F "file=@images/amazonas.jpg" \
  --output chroma_422.png

# 4:4:4 (no subsampling)
curl -X POST "http://localhost:8000/image/chroma?subsampling=4:4:4" \
  -F "file=@images/amazonas.jpg" \
  --output chroma_444.png
```

### Mini-JPEG Encode

/jpeg/encode runs a pure-Python codec, so it accepts images up to 1 MP (Ex 10); the examples use the half-size `amazonas_1_2.jpg` (~15 s). Larger images get `400 Image too large for /jpeg/encode: max 1 MP`.

```bash
# Quality factor 50 (default)
curl -X POST "http://localhost:8000/jpeg/encode?quality_factor=50" \
  -F "file=@images/amazonas_1_2.jpg"
# Response: {"size_rle_pairs":79905,"estimated_bytes":159810,"psnr":32.82,"quality_factor":50}

# Quality factor 90
curl -X POST "http://localhost:8000/jpeg/encode?quality_factor=90" \
  -F "file=@images/amazonas_1_2.jpg"
# Response: {"size_rle_pairs":163773,"estimated_bytes":327546,"psnr":40.2,"quality_factor":90}

# Quality factor 10 (high compression)
curl -X POST "http://localhost:8000/jpeg/encode?quality_factor=10" \
  -F "file=@images/amazonas_1_2.jpg"
# Response: {"size_rle_pairs":28115,"estimated_bytes":56230,"psnr":27.31,"quality_factor":10}
```

### JPEG vs JPEG2000 Battle

```bash
# Target 5KB output size (~30 s)
curl -X POST "http://localhost:8000/battle?target_size_bytes=5000" \
  -F "file=@images/amazonas.jpg"
# Response:
# {"target_size_bytes":5000,
#  "jpeg":{"size_bytes":235374,"psnr":29.94,"ssim":0.7777,"quality_param":31},
#  "jpeg2000":{"size_bytes":4012,"psnr":18.35,"ssim":0.304,"quality_param":1315},
#  "winner":"jpeg"}

# Target 20KB output size
curl -X POST "http://localhost:8000/battle?target_size_bytes=20000" \
  -F "file=@images/amazonas.jpg"
# Response:
# {"target_size_bytes":20000,
#  "jpeg":{"size_bytes":235374,"psnr":29.94,"ssim":0.7777,"quality_param":31},
#  "jpeg2000":{"size_bytes":16220,"psnr":20.29,"ssim":0.3914,"quality_param":325},
#  "winner":"jpeg"}
```

Note: for the full-size image JPEG cannot get below ~235 KB even at the
worst quality (`-q:v 31`), so it misses both targets and "wins" on quality;
JPEG2000 does hit the target size. Use a smaller image (e.g.
`images/amazonas_1_8.jpg`) for a fair comparison at these sizes.

---

## Development

### Local Development (without Docker)

```bash
# Install API + test dependencies (enough for the API and the test suite)
pip install -r requirements.txt

# The legacy S1 scripts (s1_scripts/, exercise2.py) also need matplotlib and humanize:
pip install -r requirements.txt -r requirements-s1.txt

# Run API locally. Without FFMPEG_SERVICE_URL, /image/resize and /image/chroma
# use the Pillow fallbacks and /battle returns 503.
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Run tests
pytest tests/ --cov=app --cov=services --cov-report=term-missing -v
```

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `FFMPEG_SERVICE_URL` | (unset) | URL of FFmpeg worker (e.g., `http://ffmpeg:8080`) |
| `SHARED_DATA_DIR` | `/data` | Shared volume mount path (api and worker) |
| `WORKER_LOG_LEVEL` | `INFO` | Worker log level; `DEBUG` also logs the `/health` polls |

When `FFMPEG_SERVICE_URL` is unset, `/image/resize` and `/image/chroma` use local Pillow/ColorTranslator fallbacks. `/battle` returns 503.

---

## Exercise Completion Status

| Exercise | Description | Status |
|----------|-------------|--------|
| 1 | FastAPI + Docker (health endpoint) | ✅ |
| 2 | FFmpeg Container (Dockerfile.ffmpeg) | ✅ |
| 3 | Migrate S1 to services/ | ✅ |
| 4 | Four Endpoints (color, resize, chroma, jpeg) | ✅ |
| 5 | Docker Compose (API + FFmpeg) | ✅ |
| 6 | POST /battle (JPEG vs JPEG2000) | ✅ |
| 7 | Tests & Coverage (now 192 tests, 88% coverage) | ✅ |
| 8 | README + Architecture Diagram | ✅ |
| 9 | AI infrastructure review ([AI_REVIEW.md](AI_REVIEW.md)): pinned versions, non-root, healthchecks, API 721 → 584 MB | ✅ |
| 10 | AI as attacker ([AI_ATTACKS.md](AI_ATTACKS.md)): 32 attacks, 19 worked + 3 partly → 29 blocked, 1 accepted risk | ✅ |
| Bonus | CI workflow (`.github/workflows/tests.yml`) + multi-stage API image 584 → 457 MB | ✅ |

---

## Security hardening (Exercise 10)

All 32 attacks from [AI_ATTACKS.md](AI_ATTACKS.md) were run for real with
`attacks/run_attacks.py` (report before: [docs/attacks_before.txt](docs/attacks_before.txt),
after: [docs/attacks_after.txt](docs/attacks_after.txt)). Before the fixes, 19
worked and 3 partly worked; afterwards 29 are blocked and 1 is an accepted risk.
Each fix has regression tests in `tests/test_security.py`.

| Area | What changed |
|---|---|
| FFmpeg worker | Generic `/run` removed: only `/resize`, `/chroma`, `/encode/jpeg`, `/encode/jpeg2000`, `/metrics` with validated numbers. The worker builds every command line itself (`-protocol_whitelist file`, `-max_pixels 25000000`, one output frame, max 50 MB). |
| Paths | All file names must be plain names inside `SHARED_DATA_DIR` (`safe_path()`): no absolute paths, `..` or symlink escapes. |
| Worker robustness | `ThreadingHTTPServer`, 10 s socket timeout (slowloris), `Content-Length` ≤ 64 KiB, 400 JSON for malformed bodies, 30 s ffmpeg timeout, at most 4 ffmpeg processes. |
| Uploads | Max 20 MB per upload (413, checked before reading), max 25 MP per image (Pillow bomb warning = error), images smaller than 8×8 → 400 on `/jpeg/encode`. |
| JSON | `/color/rgb-to-yuv` accepts max 10,000 pixels and 512 KB bodies. |
| Event loop | CPU-heavy routes run in the threadpool, max 4 image jobs at once (503 when busy); `/jpeg/encode` capped at 1 MP (pure-Python codec). |
| Battle | Each battle uses its own `battle_<uuid>_…` files and deletes only those (no race between parallel battles). |
| Errors | Generic client messages; details (ffmpeg stderr, paths) only in `docker compose logs`. |
| Compose | `mem_limit`, `cpus`, `pids_limit` on both services. |

Accepted risks: no authentication between API and worker (internal network
only, fixed operations), `shell=True` in two legacy service helpers only used
by `s1_scripts/`. Details and known limitations: [AI_ATTACKS.md](AI_ATTACKS.md).

---

## Screenshots

| | |
|---|---|
| Ex 1: Swagger UI at `/docs` | ![Swagger UI](docs/screenshots/exercise1.2.jpeg) |
| Ex 4: `POST /color/rgb-to-yuv` | ![rgb-to-yuv](docs/screenshots/exercise4.2.jpeg) |
| Ex 4: `POST /image/resize` | ![resize](docs/screenshots/exercise4.3.jpeg) |
| Ex 4: `POST /image/chroma` | ![chroma](docs/screenshots/exercise4.4.jpeg) |
| Ex 4: `POST /jpeg/encode` | ![jpeg encode](docs/screenshots/exercise4.5.jpeg) |
| Ex 7: pytest coverage in Docker | ![coverage](docs/screenshots/exercise7.1.jpeg) |

---

## License

Academic project for Video Coding course (UPF).