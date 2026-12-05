#!/usr/bin/env python3
"""Tiny FFmpeg HTTP worker for docker-compose Exercise 5.

Runs on port 8080 inside the ffmpeg container, executes FFmpeg commands
on files in the shared /data volume.
"""
import functools
import json
import logging
import shlex
import subprocess
import sys
import tempfile
import time
import os
import shutil
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import threading

# Shared volume path, read from the environment so the api and ffmpeg
# containers use the same setting (Ex 9, #16). Defaults to /data.
DATA_DIR = os.environ.get("SHARED_DATA_DIR", "/data")

# Request logging to stdout so `docker compose logs ffmpeg` keeps evidence of
# every request and ffmpeg command (Ex 10). /health is logged at DEBUG because
# the API and the healthcheck poll it constantly; set WORKER_LOG_LEVEL=DEBUG
# to see those too.
logging.basicConfig(
    stream=sys.stdout,
    level=os.environ.get("WORKER_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger("ffmpeg_worker")


def _logged(handler_method):
    """Log client IP, method, path, HTTP status and duration of a request.

    Wraps do_GET/do_POST without changing what they do: exceptions are
    logged and then re-raised, so error behaviour stays exactly the same.
    """
    @functools.wraps(handler_method)
    def wrapper(self):
        start = time.monotonic()
        self._status = None
        error = None
        try:
            return handler_method(self)
        except Exception as exc:
            error = exc
            raise
        finally:
            duration_ms = (time.monotonic() - start) * 1000
            path_only = urlparse(self.path).path
            level = logging.DEBUG if path_only == "/health" else logging.INFO
            logger.log(
                level,
                "request client=%s method=%s path=%r status=%s duration_ms=%.1f%s",
                self.client_address[0],
                self.command,
                self.path,
                self._status if self._status is not None else "-",
                duration_ms,
                f" exception={type(error).__name__}: {error}" if error else "",
            )
    return wrapper


class FFmpegHandler(BaseHTTPRequestHandler):
    """HTTP request handler for FFmpeg operations."""

    @_logged
    def do_GET(self):
        """Handle GET requests (health check)."""
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/health":
            self._send_json({"status": "ok"})
        else:
            self._send_error(404, f"Unknown endpoint: {path}")

    @_logged
    def do_POST(self):
        """Handle POST requests for FFmpeg operations."""
        parsed = urlparse(self.path)
        path = parsed.path

        # Read request body
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length).decode('utf-8') if content_length > 0 else '{}'

        try:
            data = json.loads(body) if body else {}
        except json.JSONDecodeError:
            self._send_error(400, "Invalid JSON")
            return

        # Route to appropriate handler
        if path == "/health":
            self._send_json({"status": "ok"})
        elif path == "/resize":
            self._handle_resize(data)
        elif path == "/chroma":
            self._handle_chroma(data)
        elif path == "/run":
            self._handle_run(data)
        else:
            self._send_error(404, f"Unknown endpoint: {path}")

    def _handle_resize(self, data):
        """Handle image resize request."""
        input_file = data.get("input_file")
        output_file = data.get("output_file")
        scale = data.get("scale", 2)

        if not input_file or not output_file:
            self._send_error(400, "Missing input_file or output_file")
            return

        input_path = os.path.join(DATA_DIR, input_file)
        output_path = os.path.join(DATA_DIR, output_file)

        if not os.path.exists(input_path):
            self._send_error(404, f"Input file not found: {input_path}")
            return

        # Run ffmpeg resize
        cmd = [
            "ffmpeg", "-y", "-i", input_path,
            "-vf", f"scale=iw/{scale}:ih/{scale}",
            output_path
        ]

        result = self._run_ffmpeg(cmd)
        self._send_json(result)

    def _handle_chroma(self, data):
        """Handle chroma subsampling request."""
        input_file = data.get("input_file")
        output_file = data.get("output_file")
        subsampling = data.get("subsampling", "4:2:0")

        if not input_file or not output_file:
            self._send_error(400, "Missing input_file or output_file")
            return

        input_path = os.path.join(DATA_DIR, input_file)
        output_path = os.path.join(DATA_DIR, output_file)

        if not os.path.exists(input_path):
            self._send_error(404, f"Input file not found: {input_path}")
            return

        # Map subsampling to pix_fmt
        pix_fmt_map = {
            "4:4:4": "yuv444p",
            "4:2:2": "yuv422p",
            "4:2:0": "yuv420p",
        }
        pix_fmt = pix_fmt_map.get(subsampling, "yuv420p")

        # Run ffmpeg chroma subsampling
        cmd = [
            "ffmpeg", "-y", "-i", input_path,
            "-pix_fmt", pix_fmt,
            output_path
        ]

        result = self._run_ffmpeg(cmd)
        self._send_json(result)

    def _handle_run(self, data):
        """Handle generic ffmpeg command execution."""
        args = data.get("args", [])
        if not args:
            self._send_error(400, "Missing args array")
            return

        # Prepend ffmpeg if not already present
        if args[0] != "ffmpeg":
            args = ["ffmpeg"] + args

        # Resolve any /data paths
        resolved_args = []
        for arg in args:
            if arg.startswith("/data/"):
                resolved_args.append(arg)
            else:
                resolved_args.append(arg)

        result = self._run_ffmpeg(resolved_args)
        self._send_json(result)

    def _run_ffmpeg(self, cmd):
        """Run ffmpeg command and return result dict."""
        # Log the exact command, its return code and duration (Ex 10).
        # shlex.join quotes each argument so the log line is unambiguous.
        start = time.monotonic()
        command_str = shlex.join(str(part) for part in cmd)
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=60,
                cwd=DATA_DIR
            )
            logger.info(
                "ffmpeg client=%s returncode=%s duration_ms=%.1f command=%s",
                self.client_address[0], result.returncode,
                (time.monotonic() - start) * 1000, command_str,
            )
            return {
                "success": result.returncode == 0,
                "returncode": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "command": " ".join(cmd)
            }
        except subprocess.TimeoutExpired:
            logger.warning(
                "ffmpeg client=%s returncode=TIMEOUT duration_ms=%.1f command=%s",
                self.client_address[0], (time.monotonic() - start) * 1000,
                command_str,
            )
            return {
                "success": False,
                "error": "FFmpeg timeout (60s)",
                "command": " ".join(cmd)
            }
        except Exception as e:
            logger.warning(
                "ffmpeg client=%s returncode=ERROR duration_ms=%.1f error=%s: %s command=%s",
                self.client_address[0], (time.monotonic() - start) * 1000,
                type(e).__name__, e, command_str,
            )
            return {
                "success": False,
                "error": str(e),
                "command": " ".join(cmd)
            }

    def _send_json(self, data, status=200):
        """Send JSON response."""
        self._status = status  # remembered for the request log line (Ex 10)
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode('utf-8'))

    def _send_error(self, status, message):
        """Send error response."""
        self._send_json({"success": False, "error": message}, status)

    def log_message(self, format, *args):
        """Suppress http.server's default stderr lines (replaced by _logged)."""
        pass


def run_server():
    """Run the HTTP server."""
    server = HTTPServer(("0.0.0.0", 8080), FFmpegHandler)
    logger.info("FFmpeg HTTP worker starting on port 8080 (data dir %s)", DATA_DIR)
    server.serve_forever()


if __name__ == "__main__":
    run_server()