# AI Review of the Infrastructure (Exercise 9)

## Introduction

- **AI used:** Claude (model Claude Opus 5.5) through the Claude Code CLI, working directly in this repository.
- **What was reviewed:** `Dockerfile`, `Dockerfile.ffmpeg`, `docker-compose.yml`, `.dockerignore` and `requirements.txt` (plus `ffmpeg_worker.py` for the `/run` endpoint and the shared-volume path).
- **How:**
  1. **Measure first.** `docker compose build` + `docker images` gave the BEFORE baseline ([docs/image_sizes_before.txt](docs/image_sizes_before.txt)). The AI then looked inside the images: `docker history` for layer sizes, `du` on `site-packages` for per-package sizes, `id -u` for the runtime user. It also grepped `app/`, `services/` and `tests/` to see which dependencies are really imported.
  2. **Review.** The AI was asked to act as a strict DevOps reviewer and produced a numbered table (file / suggestion / why / estimated impact / risk of breaking something). It was told to be honest about risks, e.g. keeping `docker compose run api pytest` working for Exercise 7.
  3. **Human decision.** We accepted, rejected or deferred every suggestion ourselves (reasons below, in our own words). Only then did the AI apply the accepted changes.
  4. **Verify.** We rebuilt from a clean volume, checked health and UIDs, tested every endpoint manually in compose (proving the FFmpeg worker is really used), ran the test suite with coverage, and measured the AFTER sizes ([docs/image_sizes_after.txt](docs/image_sizes_after.txt)).

## Image sizes: before / after

`docker images` disk usage, same machine and Docker version (29.9.3, Compose v5.7.0).

| Image | Before | After | Change | Change % |
|---|---|---|---|---|
| `videcodinglabs_2-api` | 721 MB | 584 MB | −137 MB | **−19.0%** |
| `videcodinglabs_2-ffmpeg` | 809 MB | 809 MB | 0 MB | 0.0% |
| **Total** | 1530 MB | 1393 MB | −137 MB | **−9.0%** |

Where the API saving comes from (from `docker history`):
- The `pip install` layer went from 411 MB to 298 MB (−113 MB). This is from removing matplotlib and humanize (#3) and the `uvicorn[standard]` extras (#4), including their transitive dependencies.
- The remaining ~24 MB comes from the base image. Unpinned `python:3.11-slim` had moved to Debian 13 "trixie"; the pinned `python:3.11-slim-bookworm` (#13) is Debian 12.

The FFmpeg image is unchanged: the Alpine switch (#1) was rejected (evidence below), and dropping the explicit `libopenjp2-7` (#2) saves nothing because ffmpeg pulls it in anyway.

## Suggestions and decisions

| # | File | Suggestion | Decision | Why (our reasons) |
|---|---|---|---|---|
| 1 | Dockerfile.ffmpeg | Alpine base for the FFmpeg image | **Rejected** (it was a conditional accept) | Condition: accept only if `ffmpeg -encoders \| grep openjpeg` shows the encoder and /battle still works end to end in compose. **It failed the first condition.** On `alpine:3.25` (ffmpeg 9.1), `ffmpeg -encoders \| grep -i openjpeg` returns nothing; only FFmpeg's built-in `jpeg2000` encoder exists. Running `-c:v libopenjpeg` fails with `Unknown encoder 'libopenjpeg'` … `Encoder not found` (exit 8). The current Debian image (ffmpeg 5.1.9) lists ` VF.... libopenjpeg  OpenJPEG JPEG 2000 (codec jpeg2000)` and the same command exits 0. `/battle` uses `-c:v libopenjpeg`, so the change was never applied and nothing had to be reverted. |
| 2 | Dockerfile.ffmpeg | Drop the explicit `libopenjp2-7` | **Accepted** | Only if we stay on Debian; irrelevant if #1 succeeds. *(Note: #1 failed, so applied. Verified: `dpkg -l libopenjp2-7` still shows it installed as an ffmpeg dependency, and the `libopenjpeg` encoder is still listed.)* |
| 3 | requirements.txt | Move matplotlib and humanize to `requirements-s1.txt` | **Accepted** | The API and tests never import them, so they are ~79 MB of dead weight. README "Local development" now says the S1 scripts need `pip install -r requirements.txt -r requirements-s1.txt`. |
| 4 | requirements.txt | Plain `uvicorn` instead of `uvicorn[standard]` | **Accepted** | The extras only help high-concurrency I/O workloads; our API is CPU-bound and single-user. |
| 5 | Dockerfile | Multi-stage test/runtime split | **Rejected** | It saves only ~17 MB (~2%) and breaks the exact command the exercise 7 statement requires (`docker compose run api pytest`). The gain doesn't justify the risk. |
| 6 | Dockerfile | Alpine for the API image | **Rejected** | numpy/scipy/PyWavelets/Pillow on musl means source builds or fragile wheels, slower builds and possibly different numerical results. python:3.11-slim is already a reasonable base. |
| 7 | Dockerfile, Dockerfile.ffmpeg | Non-root user | **Accepted** | Non-root user with the SAME UID (1000) in both images, /data owned by that user inside both images. *(Note: the existing volume was root-owned, so `docker compose down -v` was run first.)* |
| 8 | ffmpeg_worker.py | Lock down `/run` (arbitrary ffmpeg arguments), path handling (`os.path.join` escape) and `-vf` filter injection | **Deferred to Ex 10** | These are vulnerabilities, not infrastructure tuning. In Exercise 10 we will first demonstrate each attack for real, then fix it in its own commit with a regression test, as the exercise requires. See [AI_ATTACKS.md](AI_ATTACKS.md). |
| 9 | ffmpeg_worker.py | `ThreadingHTTPServer` + `Content-Length` cap | **Deferred to Ex 10** | Same reason as #8. See [AI_ATTACKS.md](AI_ATTACKS.md). |
| 10 | docker-compose.yml | Remove `version: "3.8"` | **Accepted** | Remove `version: "3.8"`. *(Note: Compose warned "the attribute `version` is obsolete, it will be ignored".)* |
| 11 | docker-compose.yml | Healthchecks + `depends_on: condition: service_healthy` | **Accepted** | Healthchecks with Python urllib for both services + `depends_on: ffmpeg: condition: service_healthy`. The README already promises "Up (healthy)", so the docs are currently wrong. |
| 12 | docker-compose.yml | Publish the API as `127.0.0.1:8000:8000` | **Accepted** | An unauthenticated service shouldn't be reachable from the whole LAN. |
| 13 | requirements.txt, Dockerfiles | Pin versions | **Accepted** | Pin Python package versions (from pip freeze of the current image, only the direct dependencies in requirements.txt / requirements-s1.txt) and pin base image tags (python:3.11-slim-bookworm). No sha256 digests. Builds must be reproducible when the teacher grades this. |
| 14 | Dockerfile | Delete the commented-out apt block | **Accepted** | Delete the commented-out apt block in the Dockerfile. *(Note: layer order was already correct, requirements before code.)* |
| 15 | .dockerignore | Extend it | **Accepted** | Extend .dockerignore. *(Note: added `docs/`, `s1_scripts/`, `*.md`, `requirements-s1.txt`, `.pytest_cache/`, `.coverage*`, `htmlcov/`, `.claude/`; this only shrinks the build context because the Dockerfiles copy explicit paths.)* |
| 16 | ffmpeg_worker.py, docker-compose.yml | Worker reads `SHARED_DATA_DIR` | **Accepted** | Make ffmpeg_worker.py read SHARED_DATA_DIR (default /data) so both containers use the same setting. |
| 17 | docker-compose.yml | Restart policy `unless-stopped` | **No change needed** | (agree with you) |
| 18 | Dockerfile.ffmpeg | Make the worker the default ENTRYPOINT | **Rejected** | It would break the documented Ex 2 check (`docker run --rm practice1-ffmpeg -version`). |

**Update (Ex 10):** #8 and #9 were fixed in Ex 10, each with regression tests: #8 in [77695c6](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/77695c6cd976810209a5f53b7ee3d95f9ae7c9a6) (`/run` removed), [f4696ef](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/f4696efc8407c4915330708e1adab0abd02f28d1) (paths confined to the shared dir) and [e5b48f8](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/e5b48f800fe0f3a25ebfbf84ce9c8cd988cdc80b) (no filter injection); #9 in [89db79f](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/89db79fdb608e9c5474540906580f5d4e73d70d7) (`ThreadingHTTPServer`, `Content-Length` cap, timeouts). This also resolves the first three limitations below. Details in [AI_ATTACKS.md](AI_ATTACKS.md).

### Known limitations after this exercise
- **#16 is only partly effective.** The worker now reads `SHARED_DATA_DIR`, but `services/ffmpeg_client.py` still hard-codes `/data/...` in the arguments it sends to `/run` for `/battle`. Changing `SHARED_DATA_DIR` to anything other than `/data` would still break `/battle`. We left the Ex 6 client code untouched.
- **The worker suppresses request logging** (`log_message` is overridden with `pass`), so `docker compose logs ffmpeg` cannot show which requests it served. The worker was proven to do the work in other ways (see verification).
- **The worker is single-threaded (#9, deferred).** If a long job blocks the healthcheck for 3 × 15 s, the ffmpeg container would be marked `unhealthy`. That doesn't stop a running API, but a new `docker compose run api …` would refuse to start until it is healthy again.
- The test run still shows a `StarletteDeprecationWarning` about `httpx`. Pinning (#13) keeps today's working versions, so this won't break during grading.

## Verification

| Step | Command | Result |
|---|---|---|
| Clean rebuild | `docker compose down -v && docker compose up --build -d` | Old root-owned `shared_data` volume removed; both images built; ffmpeg started first, api waited for `Healthy` |
| Health | `docker compose ps` | `practice1-api … Up (healthy) 127.0.0.1:8000->8000/tcp` and `practice1-ffmpeg … Up (healthy) 8080/tcp` |
| Non-root | `docker compose exec api id -u` / `docker compose exec ffmpeg id -u` | `1000` / `1000`; `/data` owned by `1000:1000` in both |
| Dependencies | `pip list` in api | matplotlib, humanize, uvloop, watchfiles not installed; base is Debian 12 (bookworm) |
| JPEG2000 still available | `ffmpeg -encoders \| grep openjpeg` in ffmpeg | ` VF.... libopenjpeg  OpenJPEG JPEG 2000 (codec jpeg2000)` |
| `GET /health` | `curl http://127.0.0.1:8000/health` | 200 `{"status":"ok"}` |
| `POST /color/rgb-to-yuv` | `{"pixels":[{"r":255,"g":128,"b":0}]}` | 200 `{"pixels":[{"y":146,"u":53,"v":193}]}` |
| `POST /image/resize?scale=2` | upload `images/amazonas_1_8.jpg` | 200 `image/png` (90×59). **Pixel-identical to the FFmpeg worker's output**; differs from the Pillow fallback (max pixel diff 7) |
| `POST /image/chroma?subsampling=4:2:0` | same image | 200 `image/png` (180×119). **Pixel-identical to the worker's output**; differs from the local fallback (max pixel diff 46) |
| `POST /jpeg/encode?quality_factor=50` | same image | 200 `{"size_rle_pairs":4473,"estimated_bytes":8946,"psnr":32.19,"quality_factor":50}` |
| `POST /battle?target_size_bytes=5000` | same image | 200 in ~3 s: JPEG 4832 B, PSNR 35.55, SSIM 0.9422, q:v 8 · JPEG2000 5342 B, PSNR 30.05, SSIM 0.8571, level 6 · winner `jpeg`. Sampling `docker compose top ffmpeg` during the request showed the battle's ffmpeg commands (`-q:v …`, `-c:v libopenjpeg -compression_level …`) running **inside `practice1-ffmpeg`**. `/battle` has no local fallback anyway (it returns 503 without the worker). |
| Cleanup as non-root | `ls -A /data` in ffmpeg after the requests | 0 files left |
| Tests + coverage | `docker compose run --rm api pytest --cov=app --cov=services` | **73 passed**, total coverage **72%** (≥ 70%) |
| Sizes | `docker images` | API 721 → 584 MB, FFmpeg 809 → 809 MB ([before](docs/image_sizes_before.txt) / [after](docs/image_sizes_after.txt)) |

## Bonus: smallest image

Multi-stage `Dockerfile`:
- **Builder stage:** runs `pip install --no-cache-dir --no-compile --prefix=/install`
  and deletes the self-test folders that numpy, scipy and the other packages
  ship inside `site-packages` (`*/tests`); they are never run in this image.
- **Runtime stage:** the same pinned `python:3.11-slim-bookworm` base. It
  copies only `/install` plus `app/`, `services/`, `tests/` and
  `ffmpeg_worker.py`, and runs as the non-root `app` user (UID 1000).
- **Tests stay in the image,** so the exact command the Ex 7 statement requires
  still works. Keeping that command is why Ex 9 #5 rejected a test/runtime
  split; this bonus keeps the tests and only removes build leftovers and
  unused package test suites.

| Image | Size (`docker images`) |
|---|---|
| API before Ex 9 | 721 MB |
| API after Ex 9 (single stage) | 584 MB |
| **API, bonus multi-stage** | **457 MB** (−127 MB, −21.7 % vs single stage; −36.6 % vs before Ex 9) |

Installed packages in the runtime image: 205 MB `site-packages` (the base
image itself has 14 MB). Raw output in
[docs/image_sizes_bonus.txt](docs/image_sizes_bonus.txt).

Verified with `docker compose run --rm api pytest --cov=app --cov=services`:
**192 passed, coverage 88 %**. `id` in the image gives `uid=1000(app)`, and the
whole README example set was re-run against it (see PROMPTS.md → Bonus).
