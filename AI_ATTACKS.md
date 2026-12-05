# Exercise 10: AI as Attacker

## How the attacks were found and tested

**AI used:** Claude (Claude Code, model Claude Opus 5.5), the same assistant
as in Exercise 9. The prompts are logged verbatim in
[PROMPTS.md → Exercise 10](PROMPTS.md).

**Finding the attacks.** The AI acted as a pentester. It read the whole code:
the FastAPI routers, `services/`, `ffmpeg_worker.py`, the Dockerfiles and
`docker-compose.yml`. From that it listed 32 concrete attacks, each with an
exact payload, the expected impact and a way to test it. Nothing was guessed
from the outside.

**Testing them for real.** First, request logging was added to the worker
(commit `160c682`), so every request and ffmpeg command line shows up in
`docker compose logs ffmpeg` as evidence. Then
[`attacks/run_attacks.py`](attacks/run_attacks.py) runs every attack. It runs
inside a container on the compose network, so it can reach the internal
worker exactly like the API does, while the API itself stays published only
on `127.0.0.1`. From the repository root, in PowerShell:

```powershell
docker run --rm --user root `
  --network videcodinglabs_2_practice1-network `
  -v ${PWD}:/repo -w /repo `
  -v videcodinglabs_2_shared_data:/data `
  -v /var/run/docker.sock:/var/run/docker.sock `
  videcodinglabs_2-api python attacks/run_attacks.py --out docs/attacks_after.txt
```

- **Docker socket and `--user root`:** used only to observe health, OOM kills
  and memory, and to restart a stuck container. Mounting the socket gives the
  container full control of Docker; that is acceptable for a local test tool.
- **Shared volume:** mounted only to place input files, measure #17 and
  clean up.
- **Every attack goes over HTTP.**
- **Single attacks:** `--only 13,15` re-runs just those.
- **Safety:** destructive attacks were scaled down because this runs on a
  laptop: one request at a time, client timeouts, memory guards, and attack
  files generated at runtime in a temp dir (never in the repo).

**We did not trust the first run.** The script's first run gave four wrong
"BLOCKED" verdicts, all caused by bugs in the script itself:
- **#12:** the injection payload was invalid.
- **#16:** 16384×16384 exceeds ffmpeg's maximum picture size.
- **#1 and #18:** `docker stats` sampled memory too slowly to see the spikes;
  it was replaced with a 20 ms cgroup sampler.

#11/#14 had also been judged from error text instead of checking whether the
file exists. We fixed the script and re-ran all attacks before taking the
baseline.

- **State before the fixes:** commit
  [b560895](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/b56089525bb2f62adc422eb4b58da33eb841ffde),
  with the report in [docs/attacks_before.txt](docs/attacks_before.txt) and
  the container logs in
  [docs/attacks_before_logs.txt](docs/attacks_before_logs.txt).
- **State after the fixes:** [docs/attacks_after.txt](docs/attacks_after.txt),
  one full run of all 32 attacks.
- **Result:** 19 attacks worked and 3 partly worked before → 29 blocked
  after, 1 accepted risk (#30) and 2 note-only items.

While fixing, the script was extended so that it really exercises each new
limit:
- **#3:** a probe just over the pixel limit.
- **#24:** bodies under the general size limit.
- **File checks:** a file's existence is checked via `docker exec`, because
  `/run` is gone.

Those changes are in the fix commits below. Each fix also has regression
tests in [tests/test_security.py](tests/test_security.py), 119 tests in total.
The suite now has 192 tests at 88 % coverage.

## Results

Commit links use `https://github.com/AnnickRegnard/VideCodingLabs_2/commit/<hash>`.

| # | Attack | Did it work? (before, key evidence) | Fix | Commit(s) | After |
|---|---|---|---|---|---|
| 1 | 200 MB upload | **Yes.** The whole body was accepted and read: +170 MB API RAM for a single request. | 21 MB body limit (middleware, from `Content-Length` or while streaming), 20 MB upload check before reading | [191120f](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/191120f336bdf8b6a484a53e555186e727b60869) | **Blocked:** 413 in 0.3 s, +0 MB |
| 2 | Decompression bomb 50000×50000 | No: Pillow's own limit (179 MP) refused it | (control) | – | Blocked (400) |
| 3 | Bomb just under the pixel limit | **Yes.** A 21 KB PNG of 4649×4649 cost +2.66 GB API RAM (×132,000) on `/jpeg/encode`, which timed out; the API had to be restarted. | 25 MP limit + `DecompressionBombWarning` as error; 1 MP limit on `/jpeg/encode` | [191120f](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/191120f336bdf8b6a484a53e555186e727b60869), [557f937](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/557f9371daa10ec9b1d05027f1813e3afedfa220) | **Blocked:** >25 MP → 400; resize/battle +200 MB (bounded); `/jpeg/encode` → 400 |
| 4 | One large photo on `/jpeg/encode` | **Yes.** ~2 min of pure-Python DCT inside an `async def`: the API went `unhealthy` and took 84 s to recover. | CPU work moved to the threadpool (`def` routes, max 4 jobs); 1 MP limit on `/jpeg/encode` | [557f937](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/557f9371daa10ec9b1d05027f1813e3afedfa220) | **Blocked:** 400, API stays healthy |
| 5–7 | Truncated JPEG / non-image / empty file | No (400), but the error text leaked internals (see #28) | (controls) | – | Blocked, generic message |
| 8 | Image smaller than 8×8 | **Yes:** 7×7 PNG → `500 Internal Server Error` | 400 "Image must be at least 8x8 pixels" | [191120f](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/191120f336bdf8b6a484a53e555186e727b60869) | **Blocked:** 400 |
| 9 | Client filename `../../etc/passwd` | No: uploads are stored under uuid names | (control) | – | Blocked |
| 10 | Worker path escape (`/etc/passwd`, `../`) | **Yes.** ffmpeg opened `/etc/passwd`; a different answer for missing files made a file-existence oracle. | `safe_path()`: plain names only, resolved path must stay inside `SHARED_DATA_DIR` | [f4696ef](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/f4696efc8407c4915330708e1adab0abd02f28d1) | **Blocked:** 400, same answer for every outside path |
| 11 | Worker writes outside `/data` via `output_file` | **Partly.** `/tmp/ex10_pwn_*.png` was created; system dirs were refused only thanks to the Ex 9 non-root user. | Same `safe_path()` on outputs; fixed output extension | [f4696ef](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/f4696efc8407c4915330708e1adab0abd02f28d1) | **Blocked:** 400 |
| 12 | Filter injection through `scale` | **Yes.** `sendcmd=f=/etc/passwd` quoted `root:x:0:0:root:/root:/bin/bash` in the error. | `scale` must be an int in 1..16384 before it is put into `-vf` | [e5b48f8](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/e5b48f800fe0f3a25ebfbf84ce9c8cd988cdc80b) | **Blocked:** 400 |
| 13 | `/run` reads arbitrary files | **Yes.** `/etc/passwd` (884 B), `/proc/self/environ` and the worker's own source (8,967 B) were returned in `stdout`. | `/run` removed; fixed operations only | [77695c6](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/77695c6cd976810209a5f53b7ee3d95f9ae7c9a6) | **Blocked:** 404 |
| 14 | `/run` writes outside `/data` | **Partly:** `/tmp/ex10_pwned.png` was written | `/run` removed | [77695c6](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/77695c6cd976810209a5f53b7ee3d95f9ae7c9a6) | **Blocked:** 404 |
| 15 | SSRF through ffmpeg | **Yes.** The worker fetched `http://api:8000/openapi.json` and returned 10,777 B. | `/run` removed; `-protocol_whitelist file` on every input | [77695c6](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/77695c6cd976810209a5f53b7ee3d95f9ae7c9a6) | **Blocked:** 404 |
| 16 | Long job blocks the worker | **Yes.** An 8192² job for 20 s: the worker's `/health` timed out, `/battle` → 503, resize silently fell back to Pillow, +301 MB. | `ThreadingHTTPServer`, 30 s ffmpeg timeout, `-max_pixels` 25 MP, max 4 ffmpeg processes | [89db79f](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/89db79fdb608e9c5474540906580f5d4e73d70d7) | **Blocked** (`/run` is gone; threading proven by #20 and a regression test) |
| 17 | `/run` fills the shared volume | **Yes:** 371 MB written in 0.3 s (≈1.2 GB/s) | `/run` removed; outputs are 1 frame, max 50 MB (`-frames:v 1 -fs`) | [77695c6](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/77695c6cd976810209a5f53b7ee3d95f9ae7c9a6) | **Blocked:** 404 |
| 18 | `/run` huge stdout in worker RAM | **Yes.** 173 MB of output cost +477 MB RAM and ended with a UTF-8 decode error. | `/run` removed; stdout is never returned | [77695c6](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/77695c6cd976810209a5f53b7ee3d95f9ae7c9a6) | **Blocked:** 404, +0 MB |
| 19 | Malformed bodies | **Yes:** 3/3 connections dropped without an HTTP answer | `Content-Length` required, ≤64 KiB; non-UTF-8 / non-object JSON → 400 | [89db79f](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/89db79fdb608e9c5474540906580f5d4e73d70d7) | **Blocked:** 0/3 dropped, 400 JSON |
| 20 | Slowloris on the worker (30 s) | **Yes.** `/battle` → 503, resize fell back to Pillow, and the worker went `unhealthy`. | Threaded server + 10 s socket timeout | [89db79f](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/89db79fdb608e9c5474540906580f5d4e73d70d7) | **Blocked:** resize and battle still served by the worker during the hold |
| 21, 22 | Extreme `scale` / `target_size_bytes` | No (422/400; `target=1` gives a valid but useless result) | (controls) | – | Blocked |
| 23 | Invalid chroma mode | **Partly.** The API returned 422, but the worker silently treated `bogus` as 4:2:0. | Whitelist in the worker, 400 otherwise | [e5b48f8](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/e5b48f800fe0f3a25ebfbf84ce9c8cd988cdc80b) | **Blocked:** 400 |
| 24 | 1,000,000 pixels in one JSON body | **Yes.** +1.09 GB API RAM; API `/health` took 3.3 s. | Max 10,000 pixels (Pydantic `max_length`); 512 KB body limit for `/color/*` | [05dddc1](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/05dddc1c6d4149496186f5e6cbc5c3215cf3b2f7) | **Blocked:** 413/413/422, +0 MB |
| 25 | 100 concurrent `/jpeg/encode` | **Yes.** The event loop was blocked: the API went `unhealthy`, 73/100 answered in 60 s, and it recovered after 36 s. | Threadpool (`def` routes), max 4 concurrent image jobs, 503 after 60 s waiting | [557f937](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/557f9371daa10ec9b1d05027f1813e3afedfa220) | **Blocked:** API healthy, `/health` ≤1.4 s |
| 26 | 100 concurrent resizes (temp-file collisions) | No: uuid file names | (control; re-checked after the threadpool change) | – | Blocked: 100/100 correct |
| 27 | Concurrent battles race on `/data` | **Yes.** All 8 parallel battles crashed (`FileNotFoundError` on the shared baseline glob). The API hid it only because it ran requests one at a time. | Every battle uses its own `battle_<uuid>_…` names and deletes only its own files (no glob) | [557f937](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/557f9371daa10ec9b1d05027f1813e3afedfa220), [af1c858](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/af1c858632f8b9a9aa2e726146d922b930ab69fb) | **Blocked:** 8/8 correct, 4/4 via the API in parallel |
| 28 | Information disclosure in errors | **Yes.** Errors leaked Pillow messages, `/data/` and `/etc/` paths, ffmpeg's full stderr and the command line. | Generic messages; details logged server-side; 422 no longer echoes the input | [7995f26](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/7995f260fe863400c12b27bb77e49d37676e04c2) | **Blocked:** no internals in any body |
| 29 | No resource limits in compose | **Yes:** `Memory=0 NanoCpus=0 PidsLimit=None` on both containers | `mem_limit`, `cpus`, `pids_limit` for both services | [5f79a50](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/5f79a5079de10a5fc1f69a05a4bc117c6cc28862), [af1c858](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/af1c858632f8b9a9aa2e726146d922b930ab69fb) | **Blocked:** api 1.5 GB / 2 CPU / 256 pids, ffmpeg 2 GB / 2 CPU / 512 pids |
| 30 | Worker reachable without authentication | **Yes** | Not fixed, accepted risk (see below) | – | Still works |
| 31 | `shell=True` in `ColorTranslator.resize` / `ffmpeg_metric` | Note only: not reachable from the API | Not fixed, accepted risk (see below) | – | Note only |
| 32 | Malicious media aimed at ffmpeg decoder bugs | Note only | Not fixed (see below) | – | Note only |

## Best attack: #13 + #15, the worker's `/run` endpoint

**Before.** The worker had a generic `/run` endpoint that ran
`ffmpeg <whatever args the caller sent>`. The API used it for `/battle`, but
anyone on the compose network could call it, and ffmpeg is a very powerful
program:

- **Arbitrary file read (#13).** The attacker asks ffmpeg to treat any file
  as raw video and write it to stdout:
  `-f rawvideo -pix_fmt gray -s 1x1 -i /etc/passwd -f rawvideo -`.
  The worker returned stdout in its JSON answer, so the attacker got the file
  byte for byte. We read `/etc/passwd`, `/proc/self/environ` (the container's
  environment variables, where secrets usually live) and the worker's own
  source code.
- **SSRF (#15).** ffmpeg understands `http://` inputs, so
  `-i http://api:8000/openapi.json` made the worker fetch an internal URL and
  return it (10,777 bytes). The worker can reach every service on the
  internal network; the attacker borrows that position. External URLs were
  deliberately not tried, so no traffic left the laptop.
- The same endpoint also allowed writes outside `/data` (#14), filling the
  disk (#17) and exhausting RAM (#18).

**After.** `/run` no longer exists (404). The worker offers only the
operations `/battle` actually needs:
- **`/encode/jpeg`:** input file, output file and quality `q` (int, 2..31).
- **`/encode/jpeg2000`:** input file, output file and `compression_level`
  (int, 1..100000).
- **`/metrics`:** two file names; returns PSNR and SSIM.

The worker builds every command line itself:
- **Inputs:** `-protocol_whitelist file` (no http, tcp or other protocols)
  and `-max_pixels 25000000`.
- **Outputs:** one frame (`-frames:v 1`), at most 50 MB (`-fs`), with a
  fixed extension.
- **File names:** must be plain names inside the shared dir (`safe_path()`).
- **Responses:** never include stdout, stderr or the command.

The battle results did not change: the same image gave the same q, sizes,
PSNR and SSIM before and after.

**Why remove it instead of filtering arguments.** Filtering ffmpeg arguments
is a deny-list against a huge language:
- ffmpeg has hundreds of options, dozens of demuxers and protocols, and a
  filter graph language with its own escaping. #12 showed we could inject a
  filter through a field that "only" held a number.
- A file can be read in many ways: `-i`, `concat:`, `file:`, `sendcmd`,
  `movie=`, subtitles, `-attach`, playlists. Each new ffmpeg version adds
  more.
- One missed spelling reopens the hole.

The API only ever needed three fixed operations, so an allow-list of
operations is both smaller and complete: the attacker can no longer say
*what* ffmpeg does, only *which file* to process and *one number*, and both
are validated.

## Predictions that were wrong

The attack plan was written from code reading, before any attack was run.
Running them showed these predictions were wrong:

1. **#3 bomb size.** We predicted a 13000×13000 bomb would cost ~4 GB. The
   real cost on `/jpeg/encode` is ~129 bytes per pixel, so ~20 GiB, almost
   3× the whole Docker VM. It was never sent; the script sizes the bomb to
   the VM instead (4649×4649 = 21.6 MP → +2.66 GB).
2. **#27 battle race.** We predicted *wrong results* (one user getting
   another user's image). In reality **all 8 parallel battles crashed**,
   with 0 silently wrong answers: an availability bug rather than a data
   leak. The API hid it because its `async def` endpoint ran requests one
   at a time.
3. **#22 `target_size_bytes=1`.** We predicted a 500 that leaks ffmpeg's
   error output. It returned **200**: libopenjpeg accepted the absurd
   compression level and produced a 256-byte JPEG2000 at PSNR 10.75. The
   result is garbage, but there was no crash and no leak.
4. **#16.** `16384x16384` is above ffmpeg's maximum picture size, so ffmpeg
   exits immediately; 8192×8192 was needed. We also predicted ffmpeg would
   turn `unhealthy`, but a 20 s job is shorter than the 3 × 15 s
   healthcheck window. Only the 30 s slowloris (#20) made it unhealthy.
5. **#12 technique.** The planned "`drawtext` renders the file into the
   image" attack cannot work through this `-vf` template: the value is
   inserted twice and would need double escaping, and fontconfig fails.
   `sendcmd` worked instead and leaked file lines through its error
   message.
6. **#18.** 173 MB of output cost **+477 MB** of worker RAM (≈2.8×: the
   bytes plus the failed text decode), more than expected. The worker
   returned a UTF-8 decode error instead of crashing.
7. **#17.** Faster than expected: 371 MB written in 0.3 s (~1.2 GB/s).
   Repeating it would fill the Docker VM disk in seconds.

**A fix that broke something: pids_limit 128 → 512.** Group I first set
`pids_limit: 128` for the worker. Tests and a single `/battle` passed, but the
first full attack run showed #26 at 17/100 correct and #27 at 1/8.

The worker logs explained it: ffmpeg failed with `Resource temporarily
unavailable` (EAGAIN) because it could not create threads. `pids_limit`
counts threads, and ffmpeg sizes its thread pools from the host's 16 CPUs
(`cpus: 2.0` doesn't change that). One JPEG2000 encode measured 49 threads,
so 4 parallel jobs needed ~200.

Resizes then returned 500, and battles silently skipped the failed encodes
and picked a worse result. We raised the limit to 512 in a separate commit
([af1c858](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/af1c858632f8b9a9aa2e726146d922b930ab69fb))
and ran all 32 attacks again. The lesson: a limit has to be tested under the
same concurrency the attack uses, not with one request.

## Not fixed / accepted risks

- **#30: no authentication between the API and the worker.** The worker is
  only reachable on the internal compose network; its port is `expose`d,
  not published. After the fixes it offers only fixed, validated operations
  on file names inside the shared dir. A shared token would mean creating,
  storing and rotating a secret for little gain in this project. Accepted
  residual risk: anything that can join `practice1-network` can still ask
  the worker to encode or resize files in `/data`.
- **#31: `shell=True` in `services/color.py` (`ColorTranslator.resize`) and
  `services/dwt.py` (`ffmpeg_metric`).** These build shell commands from
  f-strings, a latent command injection. No API route calls them; they are
  only reachable from the Seminar 1 scripts in `s1_scripts/`. Not fixed,
  accepted risk (the planned group J was dropped).
- **#32: malicious media aimed at ffmpeg decoder bugs.** Note only.
  Uploads through the API are decoded by Pillow and re-encoded to PNG
  before ffmpeg sees them, and `/run` no longer exists. What remains is
  keeping the pinned Debian ffmpeg package updated.

## Known limitations / future work

- **`/jpeg/encode` is capped at 1 MP.** Mini-JPEG is pure Python (~42 µs per
  pixel). `amazonas.jpg` (3.5 MP) took 151 s and `amazonas_1_2.jpg`
  (0.34 MP) 14.5 s. No cap can both keep the full-size image working and
  stop one request taking minutes, so the cap is 1 MP (~45 s worst case).
  The README examples now use `amazonas_1_2.jpg`; larger images get
  `400 Image too large for /jpeg/encode: max 1 MP`.
- **Future work: vectorise Mini-JPEG.** Processing all 8×8 blocks at once
  with NumPy/SciPy instead of one Python loop per block would make 3.5 MP
  take seconds with identical output. The cap could then go back up to the
  general 25 MP limit. This changes the teammate's Ex 1–8 code, so it needs
  output-equality tests.
- **Battle silently skips failed encodes.** `_find_best_jpeg_quality` and
  `_find_best_jpeg2000_compression` catch every exception and continue. A
  failing worker therefore shows up as a *worse* result instead of an
  error; that's how the pids_limit mistake appeared. Battle should fail
  (500) if any candidate encode fails.
- **Commit message of
  [89db79f](https://github.com/AnnickRegnard/VideCodingLabs_2/commit/89db79fdb608e9c5474540906580f5d4e73d70d7)
  is inaccurate.** It says "503-style busy error", but when all 4 ffmpeg
  slots stay busy for 30 s, the worker answers **200 with
  `{"success": false}`**. The client treats both the same way (failure).
  History was not rewritten.
- **Chroma subsampling through the worker is a no-op** (found while
  checking the README in Ex 10; pre-existing since Ex 5). The worker writes
  PNG, and PNG cannot store `yuv420p`/`yuv422p`, so ffmpeg prints
  "Incompatible pixel format … auto-selecting rgb24" and all three modes
  return the same image. The local Pillow fallback does subsample. Not
  changed (Ex 5 behaviour).
- **Images up to 25 MP still cost ~200 MB each** on resize/battle. That is
  bounded by 4 concurrent jobs and the 1.5 GB container limit, but it is
  the price of accepting real photos of that size.
