"""Security regression tests for the Exercise 10 attacks.

Each test names the attack number(s) from AI_ATTACKS.md that it guards.

Worker tests start the real FFmpegHandler on a free local port, in a thread,
with SHARED_DATA_DIR pointing at a pytest tmp dir. ffmpeg is not installed in
the API image where the tests run, so subprocess.run inside the worker module
is replaced by a fake that records the command and pretends ffmpeg succeeded.
"""
import subprocess
import threading
from http.server import HTTPServer

import pytest
import requests

import ffmpeg_worker


# ============================================================
# Worker fixture: real HTTP server + recorded ffmpeg commands
# ============================================================

class FakeFFmpeg:
    """Stand-in for subprocess.run: records commands, returns canned output."""

    def __init__(self):
        self.commands = []
        self.stderr = ""

    def __call__(self, cmd, **kwargs):
        self.commands.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr=self.stderr)


@pytest.fixture
def worker(tmp_path, monkeypatch):
    """Yield (base_url, fake_ffmpeg, data_dir) for a worker on a free port."""
    fake = FakeFFmpeg()
    monkeypatch.setattr(ffmpeg_worker, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(ffmpeg_worker.subprocess, "run", fake)
    server = HTTPServer(("127.0.0.1", 0), ffmpeg_worker.FFmpegHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    (tmp_path / "in.png").write_bytes(b"\x89PNG fake")
    yield f"http://127.0.0.1:{server.server_address[1]}", fake, tmp_path
    server.shutdown()
    server.server_close()


def _post(base, path, payload):
    return requests.post(f"{base}{path}", json=payload, timeout=5)


# ============================================================
# Group A: generic /run replaced by fixed operations
# (#13 file read, #14 file write, #15 SSRF, #17 disk fill, #18 huge stdout)
# ============================================================

def test_run_endpoint_removed(worker):
    """#13/#14/#15/#17/#18: arbitrary ffmpeg arguments are no longer accepted."""
    base, fake, _ = worker
    r = _post(base, "/run", {"args": ["-i", "/etc/passwd", "-f", "rawvideo", "-"]})
    assert r.status_code == 404
    assert fake.commands == []


def test_encode_jpeg_builds_fixed_command(worker):
    """The worker builds the command; only q and file names come from the caller."""
    base, fake, data_dir = worker
    r = _post(base, "/encode/jpeg", {"input_file": "in.png", "output_file": "o.jpg", "q": 5})
    assert r.status_code == 200 and r.json()["success"] is True
    cmd = fake.commands[0]
    assert cmd[cmd.index("-q:v") + 1] == "5"
    assert cmd[cmd.index("-protocol_whitelist") + 1] == "file"      # #15
    assert cmd[cmd.index("-frames:v") + 1] == "1"                   # #17/#18
    assert cmd[cmd.index("-fs") + 1] == str(ffmpeg_worker.MAX_OUTPUT_BYTES)
    assert cmd[-1] == str(data_dir / "o.jpg")


@pytest.mark.parametrize("q", [1, 32, "5", 2.5, True, None])
def test_encode_jpeg_rejects_bad_quality(worker, q):
    base, fake, _ = worker
    r = _post(base, "/encode/jpeg", {"input_file": "in.png", "output_file": "o.jpg", "q": q})
    assert r.status_code == 400
    assert fake.commands == []


def test_encode_jpeg_rejects_other_output_formats(worker):
    """#17/#18: the caller cannot pick a raw video container as output."""
    base, fake, _ = worker
    r = _post(base, "/encode/jpeg", {"input_file": "in.png", "output_file": "fill.avi", "q": 5})
    assert r.status_code == 400
    assert fake.commands == []


def test_encode_jpeg2000_level_validated(worker):
    base, fake, _ = worker
    ok = _post(base, "/encode/jpeg2000",
               {"input_file": "in.png", "output_file": "o.jp2", "compression_level": 12})
    assert ok.status_code == 200
    assert "libopenjpeg" in fake.commands[0]
    bad = _post(base, "/encode/jpeg2000",
                {"input_file": "in.png", "output_file": "o.jp2", "compression_level": 0})
    assert bad.status_code == 400
    assert len(fake.commands) == 1


def test_metrics_parses_psnr_and_ssim(worker):
    base, fake, data_dir = worker
    (data_dir / "d.jpg").write_bytes(b"x")
    fake.stderr = ("[Parsed_psnr_0 @ 0x1] PSNR y:40 u:41 v:42 average:35.55 min:30 max:40\n"
                   "[Parsed_ssim_0 @ 0x2] SSIM Y:0.9 U:0.9 V:0.9 All:0.9422 (12.4)\n")
    r = _post(base, "/metrics", {"reference_file": "in.png", "distorted_file": "d.jpg"})
    assert r.status_code == 200
    assert r.json()["psnr"] == pytest.approx(35.55)
    assert r.json()["ssim"] == pytest.approx(0.9422)
    for cmd in fake.commands:
        assert cmd.count("-protocol_whitelist") == 2   # both inputs restricted


def test_parse_metric_missing_returns_zero():
    assert ffmpeg_worker.parse_metric("psnr", "no metric here") == 0.0


# ============================================================
# Group B: every path confined to the shared directory
# (#10 path escape / existence oracle, #11 writes outside /data)
# ============================================================

BAD_NAMES = ["/etc/passwd", "../etc/passwd", "../../tmp/x.png", "sub/x.png",
             "..", ".", "", "a\\b.png", "/tmp/ex10_pwn.png", "x\x00.png"]


@pytest.mark.parametrize("name", BAD_NAMES)
def test_safe_path_rejects(name, tmp_path, monkeypatch):
    monkeypatch.setattr(ffmpeg_worker, "DATA_DIR", str(tmp_path))
    assert ffmpeg_worker.safe_path(name) is None


def test_safe_path_accepts_plain_name(tmp_path, monkeypatch):
    monkeypatch.setattr(ffmpeg_worker, "DATA_DIR", str(tmp_path))
    assert ffmpeg_worker.safe_path("in.png") == str((tmp_path / "in.png").resolve())


def test_safe_path_rejects_symlink_escape(tmp_path, monkeypatch):
    """A symlink planted in the shared dir must not lead outside it."""
    monkeypatch.setattr(ffmpeg_worker, "DATA_DIR", str(tmp_path))
    (tmp_path / "link.png").symlink_to("/etc/passwd")
    assert ffmpeg_worker.safe_path("link.png") is None


@pytest.mark.parametrize("endpoint,payload", [
    ("/resize", {"input_file": "/etc/passwd", "output_file": "o.png", "scale": 2}),
    ("/chroma", {"input_file": "../etc/hostname", "output_file": "o.png"}),
    ("/chroma", {"input_file": "in.png", "output_file": "/tmp/ex10_pwn.png"}),
    ("/resize", {"input_file": "in.png", "output_file": "../tmp/x.png", "scale": 2}),
    ("/encode/jpeg", {"input_file": "in.png", "output_file": "../o.jpg", "q": 5}),
    ("/encode/jpeg2000", {"input_file": "/etc/passwd", "output_file": "o.jp2",
                          "compression_level": 5}),
    ("/metrics", {"reference_file": "/etc/passwd", "distorted_file": "in.png"}),
])
def test_endpoints_reject_paths_outside_shared_dir(worker, endpoint, payload):
    """#10/#11: no endpoint runs ffmpeg on a path outside the shared dir."""
    base, fake, _ = worker
    r = _post(base, endpoint, payload)
    assert r.status_code == 400
    assert fake.commands == []


def test_no_existence_oracle(worker):
    """#10: existing and missing system files get the same answer."""
    base, _, _ = worker
    existing = _post(base, "/resize", {"input_file": "/etc/passwd", "output_file": "o.png"})
    missing = _post(base, "/resize", {"input_file": "/etc/nope", "output_file": "o.png"})
    assert existing.status_code == missing.status_code == 400
    assert existing.json() == missing.json()


# ============================================================
# Group C: resize/chroma parameters validated
# (#12 filter injection through `scale`, #23 silent chroma fallback)
# ============================================================

INJECTION = "1:ih/1,sendcmd=f=/etc/passwd,metadata=mode=add:key=k:value='"


@pytest.mark.parametrize("scale", [INJECTION, "2", 0, -1, 2.5, True, None,
                                   ffmpeg_worker.MAX_SCALE + 1, [2]])
def test_resize_rejects_bad_scale(worker, scale):
    """#12: only an int in range reaches the -vf filter string."""
    base, fake, _ = worker
    r = _post(base, "/resize", {"input_file": "in.png", "output_file": "o.png", "scale": scale})
    assert r.status_code == 400
    assert fake.commands == []


def test_resize_valid_scale_builds_plain_filter(worker):
    base, fake, _ = worker
    r = _post(base, "/resize", {"input_file": "in.png", "output_file": "o.png", "scale": 4})
    assert r.status_code == 200
    cmd = fake.commands[0]
    assert cmd[cmd.index("-vf") + 1] == "scale=iw/4:ih/4"


def test_resize_default_scale_is_two(worker):
    base, fake, _ = worker
    r = _post(base, "/resize", {"input_file": "in.png", "output_file": "o.png"})
    assert r.status_code == 200
    assert "scale=iw/2:ih/2" in fake.commands[0]


@pytest.mark.parametrize("mode", ["4:1:1", "yuv444p", "", 420, None])
def test_chroma_rejects_unknown_mode(worker, mode):
    """#23: no silent fallback to 4:2:0 for an unknown mode."""
    base, fake, _ = worker
    r = _post(base, "/chroma", {"input_file": "in.png", "output_file": "o.png",
                                "subsampling": mode})
    assert r.status_code == 400
    assert fake.commands == []


@pytest.mark.parametrize("mode,pix_fmt", [("4:4:4", "yuv444p"), ("4:2:2", "yuv422p"),
                                          ("4:2:0", "yuv420p")])
def test_chroma_valid_modes(worker, mode, pix_fmt):
    base, fake, _ = worker
    r = _post(base, "/chroma", {"input_file": "in.png", "output_file": "o.png",
                                "subsampling": mode})
    assert r.status_code == 200
    cmd = fake.commands[0]
    assert cmd[cmd.index("-pix_fmt") + 1] == pix_fmt
