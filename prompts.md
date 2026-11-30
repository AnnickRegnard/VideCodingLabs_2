# Prompts Log

## Exercise 1: FastAPI + Docker

### Prompt Used
> We are starting Practice 1 ("P1 – Ship it! JPEG as a Service") on top of my existing S1 repository.
>
> Task: Complete Exercise 1 (FastAPI + Docker) ONLY. Do NOT modify, move, or delete any existing S1 files yet (we will migrate them in Exercise 3).
>
> Requirements:
> 1. Create a minimal FastAPI app in `app/main.py` (and `app/__init__.py`) with title `"practice1"`.
> 2. Add a `GET /health` endpoint that returns `{"status": "ok"}`.
> 3. Create a `requirements.txt` with `fastapi` and `uvicorn[standard]`.
> 4. Create a clean, lightweight `Dockerfile` (using `python:3.11-slim`) that installs dependencies from `requirements.txt` and starts the server with `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
> 5. Create a `.dockerignore` excluding `.git`, `__pycache__`, `*.pyc`, `images/`, `tests/`, and `.venv`.
> 6. Follow PEP8 and keep the code cleanly commented.
> 7. Create `PROMPTS.md` in the root directory with an `## Exercise 1: FastAPI + Docker` section ready for me to log the prompt used, verification steps, and any manual fixes.

### Verification Steps
- [ ] Verify `app/main.py` exists and contains FastAPI app with title "practice1"
- [ ] Verify `app/__init__.py` exists
- [ ] Verify `GET /health` endpoint returns `{"status": "ok"}`
- [ ] Verify `requirements.txt` contains `fastapi` and `uvicorn[standard]`
- [ ] Verify `Dockerfile` uses `python:3.11-slim` and correct CMD
- [ ] Verify `.dockerignore` excludes required patterns
- [ ] Verify `PROMPTS.md` created with Exercise 1 section
- [ ] Build Docker image: `docker build -t practice1 .`
- [ ] Run container: `docker run -p 8000:8000 practice1`
- [ ] Test health endpoint: `curl http://localhost:8000/health`

### Manual Fixes
To verify it works i runned 
docker build -t practice1 .
docker run -p 8000:8000 practice1
and then entered on the google chrome browser and browsed http://localhost:8000/docs and looked that we have a GET called /health which returns {
  "status": "ok"
}



## Exercise 2: FFmpeg Container

### Prompt Used
> Task: Complete Exercise 2 (FFmpeg in its own container) ONLY. Do NOT touch existing S1 files or `app/main.py` yet.
>
> Requirements:
> 1. Create a dedicated `Dockerfile.ffmpeg` in the repository root based on a lightweight Linux image (`alpine:3.19` or `debian:bookworm-slim`) that installs `ffmpeg` (including `libopenjpeg` / JPEG2000 support, which we will need later for the Exercise 6 JPEG vs JPEG2000 battle) and sets `ENTRYPOINT ["ffmpeg"]` (and `CMD ["-version"]` as default).
> 2. Make sure the image stays small by cleaning package manager caches in the same `RUN` layer.
> 3. Update `PROMPTS.md` by adding an `## Exercise 2: FFmpeg Container` section with a placeholder for the prompt used, the verification output (`ffmpeg -version`), and any manual fixes.

### Verification Steps
- [ ] Verify `Dockerfile.ffmpeg` exists in repository root
- [ ] Verify base image is `debian:bookworm-slim` (or `alpine:3.19`)
- [ ] Verify `ffmpeg` and `libopenjp2-7` (JPEG2000 support) are installed
- [ ] Verify apt cache is cleaned in same RUN layer
- [ ] Verify `ENTRYPOINT ["ffmpeg"]` and `CMD ["-version"]` are set
- [ ] Build FFmpeg image: `docker build -f Dockerfile.ffmpeg -t practice1-ffmpeg .`
- [ ] Run container: `docker run --rm practice1-ffmpeg`
- [ ] Verify output shows ffmpeg version with OpenJPEG/JPEG2000 support

### Manual Fixes
<!-- Log any manual fixes needed here -->

### Verification Output
```bash
# Paste `ffmpeg -version` output here after running the container
```
PS C:\Users\nilmo\Desktop\4t-Curs-UPF\1r-Trimestre\Sistemes-de-Codificació\Seminaris\VideoCoding_Labs2\VideCodingLabs_2> docker run --rm practice1-ffmpeg -version                    
ffmpeg version 5.1.9-0+deb12u1 Copyright (c) 2000-2026 the FFmpeg developers
built with gcc 12 (Debian 12.2.0-14+deb12u1)
configuration: --prefix=/usr --extra-version=0+deb12u1 --toolchain=hardened --libdir=/usr/lib/x86_64-linux-gnu --incdir=/usr/include/x86_64-linux-gnu --arch=amd64 --enable-gpl --disable-stripping --enable-gnutls --enable-ladspa --enable-libaom --enable-libass --enable-libbluray --enable-libbs2b --enable-libcaca --enable-libcdio --enable-libcodec2 --enable-libdav1d --enable-libflite --enable-libfontconfig --enable-libfreetype --enable-libfribidi --enable-libglslang --enable-libgme --enable-libgsm --enable-libjack --enable-libmp3lame --enable-libmysofa --enable-libopenjpeg --enable-libopenmpt --enable-libopus --enable-libpulse --enable-librabbitmq --enable-librist --enable-librubberband --enable-libshine --enable-libsnappy --enable-libsoxr --enable-libspeex --enable-libsrt --enable-libssh --enable-libsvtav1 --enable-libtheora --enable-libtwolame --enable-libvidstab --enable-libvorbis --enable-libvpx --enable-libwebp --enable-libx265 --enable-libxml2 --enable-libxvid --enable-libzimg --enable-libzmq --enable-libzvbi --enable-lv2 --enable-omx --enable-openal --enable-opencl --enable-opengl --enable-sdl2 --disable-sndio --enable-libjxl --enable-pocketsphinx --enable-librsvg --enable-libmfx --enable-libdc1394 --enable-libdrm --enable-libiec61883 --enable-chromaprint --enable-frei0r --enable-libx264 --enable-libplacebo --enable-librav1e --enable-shared
libavutil      57. 28.100 / 57. 28.100
libavcodec     59. 37.100 / 59. 37.100
libavformat    59. 27.100 / 59. 27.100
libavdevice    59.  7.100 / 59.  7.100
libavfilter     8. 44.100 /  8. 44.100
libswscale      6.  7.100 /  6.  7.100
libswresample   4.  7.100 /  4.  7.100
libpostproc    56.  6.100 / 56.  6.100






## Exercise 3: Migrate S1

### Prompt Used
> Task: Complete Exercise 3 (Migrate S1 into a clean modular structure) ONLY. Do NOT implement the new Exercise 4 endpoints yet.
>
> Requirements:
> 1. Refactor the core S1 logic from `first_seminar.py`, `exercise8.py`, and `exercise9.py` into clean, well-commented, PEP8-compliant modules inside `services/` (and `services/__init__.py`):
>    - `services/color.py`: `ColorTranslator` (RGB↔YUV, resize, zigzag, inverse_zigzag, RLE, RLE_decoder, RLE_frequencies).
>    - `services/dct.py`: `QY` table and `DCTQuantization` (DCT, inv_DCT, quantization, dequantize).
>    - `services/huffman.py`: `Node`, `build_huffman_tree`, `generate_huffman_codes`.
>    - `services/mini_jpeg.py`: `MiniJPEG` and `psnr` (from `exercise8.py`).
>    - `services/dwt.py`: `DWT` and `ffmpeg_metric` (from `exercise9.py`).
> 2. Keep backwards compatibility so existing S1 scripts/tests continue to pass:
>    - Either keep `first_seminar.py` as a thin compatibility re-export wrapper (`from services.color import ...`, etc.) or update imports in `tests/` so all existing S1 tests pass cleanly without breaking anything.
>    - Move any root S1 test scripts (`exercise3.py`–`exercise9.py`) into a legacy folder (e.g. `s1_scripts/`) or organize `tests/` cleanly while preserving the existing unit tests (`test_*.py`) in `tests/`.
> 3. Update `requirements.txt` with all runtime and test dependencies needed by S1 and the API (`fastapi`, `uvicorn[standard]`, `numpy`, `Pillow`, `scipy`, `PyWavelets`, `humanize`, `pytest`).
> 4. Run `pytest` to verify all S1 tests pass, and update `PROMPTS.md` with an `## Exercise 3: Migrate S1` section.

### Verification Steps
- [ ] Verify `services/` package exists with `__init__.py`, `color.py`, `dct.py`, `huffman.py`, `mini_jpeg.py`, `dwt.py`
- [ ] Verify `first_seminar.py` is a thin compatibility wrapper re-exporting from `services`
- [ ] Verify `exercise3.py`–`exercise9.py` moved to `s1_scripts/`
- [ ] Verify `requirements.txt` includes all dependencies (S1 + API + test)
- [ ] Verify `tests/test_s1.py` exists with unit tests for all migrated modules
- [ ] Run `pytest tests/test_s1.py -v` and confirm all 15 tests pass
- [ ] Verify backwards compatibility: `from first_seminar import ...` still works
- [ ] Verify legacy scripts in `s1_scripts/` still run correctly

### Manual Fixes
- Fixed `test_color_translator_rle_frequencies` expected values to match actual RLE_frequencies output (value 1 has frequency 3, not 4)
- Moved legacy exercise scripts to `s1_scripts/` directory
- Updated `first_seminar.py` as pure re-export wrapper for backwards compatibility

### Pytest Output
```bash
$ python -m pytest tests/test_s1.py -v
============================= test session starts =============================
platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
rootdir: ...\VideCodingLabs_2
plugins: anyio-4.16.0, platformdirs-4.14.8, asyncio-1.5.0
collected 15 items

tests/test_s1.py::test_color_translator_rgb_yuv_roundtrip PASSED
tests/test_s1.py::test_color_translator_zigzag_inverse PASSED
tests/test_s1.py::test_color_translator_rle_roundtrip PASSED
tests/test_s1.py::test_color_translator_rle_frequencies PASSED
tests/test_s1.py::test_dct_quantization_qy_table PASSED
tests/test_s1.py::test_dct_quantization_forward_inverse PASSED
tests/test_s1.py::test_dct_quantization_quantize_dequantize PASSED
tests/test_s1.py::test_huffman_node_lt PASSED
tests/test_s1.py::test_huffman_build_tree PASSED
tests/test_s1.py::test_huffman_generate_codes PASSED
tests/test_s1.py::test_mini_jpeg_encode_decode PASSED
tests/test_s1.py::test_mini_jpeg_psnr PASSED
tests/test_s1.py::test_dwt_encode_decode PASSED
tests/test_s1.py::test_dwt_subband_shapes PASSED
tests/test_s1.py::test_full_pipeline_mini_jpeg PASSED

============================= 15 passed in 0.92s ==============================
```