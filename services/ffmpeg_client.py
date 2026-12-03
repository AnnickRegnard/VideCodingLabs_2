"""FFmpeg HTTP client for communicating with the ffmpeg container.

Provides a clean interface for the API to call the FFmpeg worker service.
Falls back to local processing when FFMPEG_SERVICE_URL is not set.
"""
import os
import uuid
import requests
import tempfile
import shutil
from pathlib import Path
from typing import Optional, Tuple, Dict, Any
import numpy as np
from PIL import Image


class FFmpegClient:
    """Client for communicating with the FFmpeg HTTP worker service."""

    def __init__(self, base_url: Optional[str] = None, shared_data_dir: Optional[str] = None):
        """Initialize the FFmpeg client.

        Args:
            base_url: Base URL of the FFmpeg service (e.g., http://ffmpeg:8080).
                     If None, reads from FFMPEG_SERVICE_URL env var.
            shared_data_dir: Shared data directory path. If None, reads from
                           SHARED_DATA_DIR env var or defaults to /data.
        """
        self.base_url = base_url or os.environ.get("FFMPEG_SERVICE_URL")
        self.shared_data_dir = Path(shared_data_dir or os.environ.get("SHARED_DATA_DIR", "/data"))

        # Ensure shared data directory exists
        self.shared_data_dir.mkdir(parents=True, exist_ok=True)

    def is_available(self) -> bool:
        """Check if FFmpeg service is configured and reachable."""
        if not self.base_url:
            return False
        try:
            response = requests.get(f"{self.base_url}/health", timeout=2)
            return response.status_code == 200
        except Exception:
            return False

    def _save_temp_image(self, img_array: np.ndarray, prefix: str = "input") -> str:
        """Save image array to shared data directory, return filename."""
        filename = f"{prefix}_{uuid.uuid4().hex}.png"
        filepath = self.shared_data_dir / filename
        img = Image.fromarray(img_array.astype(np.uint8))
        img.save(filepath, format="PNG")
        return filename

    def _load_temp_image(self, filename: str) -> np.ndarray:
        """Load image from shared data directory."""
        filepath = self.shared_data_dir / filename
        img = Image.open(filepath)
        if img.mode != "RGB":
            img = img.convert("RGB")
        return np.array(img)

    def _cleanup(self, *filenames: str):
        """Remove temporary files from shared data directory."""
        for filename in filenames:
            filepath = self.shared_data_dir / filename
            try:
                filepath.unlink(missing_ok=True)
            except Exception:
                pass  # Ignore cleanup errors

    def resize(self, img_array: np.ndarray, scale: int) -> np.ndarray:
        """Resize image using FFmpeg service or local fallback.

        Args:
            img_array: Input image as numpy array (H, W, 3) RGB.
            scale: Downscale factor.

        Returns:
            Resized image as numpy array.
        """
        if self.is_available():
            return self._resize_remote(img_array, scale)
        else:
            return self._resize_local(img_array, scale)

    def _resize_remote(self, img_array: np.ndarray, scale: int) -> np.ndarray:
        """Resize via FFmpeg HTTP service."""
        input_filename = self._save_temp_image(img_array, "resize_in")
        output_filename = f"resize_out_{uuid.uuid4().hex}.png"

        try:
            response = requests.post(
                f"{self.base_url}/resize",
                json={
                    "input_file": input_filename,
                    "output_file": output_filename,
                    "scale": scale
                },
                timeout=30
            )
            response.raise_for_status()
            result = response.json()

            if not result.get("success"):
                raise RuntimeError(f"FFmpeg resize failed: {result.get('stderr', result.get('error'))}")

            output_array = self._load_temp_image(output_filename)
            return output_array

        finally:
            self._cleanup(input_filename, output_filename)

    def _resize_local(self, img_array: np.ndarray, scale: int) -> np.ndarray:
        """Local fallback using Pillow."""
        h, w = img_array.shape[:2]
        new_h, new_w = h // scale, w // scale
        if new_h == 0 or new_w == 0:
            raise ValueError("Scale too large for image dimensions")

        img = Image.fromarray(img_array)
        resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
        return np.array(resized)

    def chroma_subsampling(self, img_array: np.ndarray, subsampling: str) -> np.ndarray:
        """Apply chroma subsampling using FFmpeg service or local fallback.

        Args:
            img_array: Input image as numpy array (H, W, 3) RGB.
            subsampling: One of "4:4:4", "4:2:2", "4:2:0".

        Returns:
            Processed image as numpy array.
        """
        if self.is_available():
            return self._chroma_remote(img_array, subsampling)
        else:
            return self._chroma_local(img_array, subsampling)

    def _chroma_remote(self, img_array: np.ndarray, subsampling: str) -> np.ndarray:
        """Chroma subsampling via FFmpeg HTTP service."""
        input_filename = self._save_temp_image(img_array, "chroma_in")
        output_filename = f"chroma_out_{uuid.uuid4().hex}.png"

        try:
            response = requests.post(
                f"{self.base_url}/chroma",
                json={
                    "input_file": input_filename,
                    "output_file": output_filename,
                    "subsampling": subsampling
                },
                timeout=30
            )
            response.raise_for_status()
            result = response.json()

            if not result.get("success"):
                raise RuntimeError(f"FFmpeg chroma failed: {result.get('stderr', result.get('error'))}")

            output_array = self._load_temp_image(output_filename)
            return output_array

        finally:
            self._cleanup(input_filename, output_filename)

    def _chroma_local(self, img_array: np.ndarray, subsampling: str) -> np.ndarray:
        """Local fallback using ColorTranslator."""
        from services.color import ColorTranslator

        def _chroma_subsample_upsample(channel: np.ndarray, mode: str) -> np.ndarray:
            h, w = channel.shape
            if mode == "4:4:4":
                return channel
            elif mode == "4:2:2":
                subsampled = channel[:, ::2]
                upsampled = np.repeat(subsampled, 2, axis=1)
                if upsampled.shape[1] > w:
                    upsampled = upsampled[:, :w]
                return upsampled
            elif mode == "4:2:0":
                subsampled = channel[::2, ::2]
                upsampled = np.repeat(np.repeat(subsampled, 2, axis=0), 2, axis=1)
                if upsampled.shape[0] > h:
                    upsampled = upsampled[:h, :]
                if upsampled.shape[1] > w:
                    upsampled = upsampled[:, :w]
                return upsampled
            else:
                raise ValueError(f"Unknown subsampling mode: {mode}")

        ct = ColorTranslator(img_array)
        yuv = ct.rgb_to_yuv()

        y = yuv[:, :, 0]
        u = _chroma_subsample_upsample(yuv[:, :, 1], subsampling)
        v = _chroma_subsample_upsample(yuv[:, :, 2], subsampling)

        yuv_processed = np.dstack((y, u, v))
        ct2 = ColorTranslator(yuv_processed)
        return ct2.yuv_to_rgb()

    # ============================================================
    # Battle: JPEG vs JPEG2000
    # ============================================================

    def _run_ffmpeg_command(self, cmd: list) -> Dict[str, Any]:
        """Run an FFmpeg command via the HTTP worker's /run endpoint."""
        if not self.is_available():
            raise RuntimeError("FFmpeg service not available")

        response = requests.post(
            f"{self.base_url}/run",
            json={"args": cmd},
            timeout=60
        )
        response.raise_for_status()
        result = response.json()

        if not result.get("success"):
            raise RuntimeError(f"FFmpeg command failed: {result.get('stderr', result.get('error'))}")
        return result

    def _get_file_size(self, filename: str) -> int:
        """Get file size in bytes from shared data directory."""
        filepath = self.shared_data_dir / filename
        return filepath.stat().st_size if filepath.exists() else 0

    def _compute_metrics(self, original_file: str, compressed_file: str) -> Tuple[float, float]:
        """Compute PSNR and SSIM between two images using FFmpeg.

        Args:
            original_file: Filename of original image in /data
            compressed_file: Filename of compressed image in /data

        Returns:
            Tuple of (psnr, ssim)
        """
        # Use the /run endpoint to execute ffmpeg with psnr and ssim filters
        # PSNR
        psnr_cmd = [
            "ffmpeg", "-i", f"/data/{compressed_file}",
            "-i", f"/data/{original_file}",
            "-lavfi", "psnr", "-f", "null", "-"
        ]
        psnr_result = self._run_ffmpeg_command(psnr_cmd)
        psnr = self._parse_psnr(psnr_result.get("stderr", ""))

        # SSIM
        ssim_cmd = [
            "ffmpeg", "-i", f"/data/{compressed_file}",
            "-i", f"/data/{original_file}",
            "-lavfi", "ssim", "-f", "null", "-"
        ]
        ssim_result = self._run_ffmpeg_command(ssim_cmd)
        ssim = self._parse_ssim(ssim_result.get("stderr", ""))

        return psnr, ssim

    def _parse_psnr(self, stderr: str) -> float:
        """Parse PSNR value from ffmpeg stderr."""
        for line in stderr.splitlines():
            if "Parsed_psnr" in line and "average:" in line:
                try:
                    return float(line.split("average:")[1].split()[0])
                except (IndexError, ValueError):
                    pass
        return 0.0

    def _parse_ssim(self, stderr: str) -> float:
        """Parse SSIM value from ffmpeg stderr."""
        for line in stderr.splitlines():
            if "Parsed_ssim" in line and "All:" in line:
                try:
                    return float(line.split("All:")[1].split()[0])
                except (IndexError, ValueError):
                    pass
        return 0.0

    def _find_best_jpeg_quality(self, input_file: str, target_size: int) -> Tuple[int, str, int]:
        """Find the JPEG quality (-q:v) that produces file size closest to target.

        Args:
            input_file: Input filename in /data
            target_size: Target file size in bytes

        Returns:
            Tuple of (best_q, output_filename, output_size)
        """
        best_q = 2
        best_size = 0
        best_output = ""
        min_diff = float('inf')

        # JPEG -q:v ranges from 2 (best) to 31 (worst)
        for q in range(2, 32):
            output_file = f"battle_jpeg_q{q}_{uuid.uuid4().hex[:8]}.jpg"
            cmd = [
                "ffmpeg", "-y", "-loglevel", "error",
                "-i", f"/data/{input_file}",
                "-q:v", str(q),
                "-update", "1",
                f"/data/{output_file}"
            ]
            try:
                self._run_ffmpeg_command(cmd)
                size = self._get_file_size(output_file)
                diff = abs(size - target_size)

                if diff < min_diff:
                    min_diff = diff
                    best_q = q
                    best_size = size
                    best_output = output_file

                # Early exit if we're very close
                if diff < target_size * 0.01:  # within 1%
                    break
            except Exception:
                # Clean up failed output
                self._cleanup(output_file)
                continue

        return best_q, best_output, best_size

    def _find_best_jpeg2000_compression(self, input_file: str, target_size: int, raw_size: int) -> Tuple[int, str, int]:
        """Find the JPEG2000 compression_level that produces file size closest to target.

        Args:
            input_file: Input filename in /data
            target_size: Target file size in bytes
            raw_size: Raw (uncompressed) image size in bytes

        Returns:
            Tuple of (best_compression_level, output_filename, output_size)
        """
        # Starting compression level: raw_size / target_size
        start_level = max(1, round(raw_size / target_size))
        best_level = start_level
        best_size = 0
        best_output = ""
        min_diff = float('inf')

        # Search around the starting level
        search_range = range(max(1, start_level - 5), start_level + 10)

        for level in search_range:
            output_file = f"battle_j2k_l{level}_{uuid.uuid4().hex[:8]}.jp2"
            cmd = [
                "ffmpeg", "-y", "-loglevel", "error",
                "-i", f"/data/{input_file}",
                "-c:v", "libopenjpeg",
                "-compression_level", str(level),
                "-update", "1",
                f"/data/{output_file}"
            ]
            try:
                self._run_ffmpeg_command(cmd)
                size = self._get_file_size(output_file)
                diff = abs(size - target_size)

                if diff < min_diff:
                    min_diff = diff
                    best_level = level
                    best_size = size
                    best_output = output_file

                # Early exit if very close
                if diff < target_size * 0.01:
                    break
            except Exception:
                self._cleanup(output_file)
                continue

        return best_level, best_output, best_size

    def battle(self, img_array: np.ndarray, target_size_bytes: int) -> Dict[str, Any]:
        """Run JPEG vs JPEG2000 battle.

        Args:
            img_array: Input image as numpy array (H, W, 3) RGB.
            target_size_bytes: Target file size in bytes.

        Returns:
            Dict with battle results.
        """
        if not self.is_available():
            raise RuntimeError("FFmpeg service not available for battle")

        # Save input as baseline (PNG for lossless reference)
        baseline_file = f"battle_baseline_{uuid.uuid4().hex[:8]}.png"
        self._save_temp_image(img_array, prefix="battle_baseline")
        # Rename to our controlled name
        import os
        temp_files = list(self.shared_data_dir.glob("battle_baseline_*.png"))
        if temp_files:
            temp_files[0].rename(self.shared_data_dir / baseline_file)

        try:
            # Get raw size (baseline PNG size)
            raw_size = self._get_file_size(baseline_file)

            # Find best JPEG quality
            jpeg_q, jpeg_file, jpeg_size = self._find_best_jpeg_quality(baseline_file, target_size_bytes)

            # Find best JPEG2000 compression level
            j2k_level, j2k_file, j2k_size = self._find_best_jpeg2000_compression(
                baseline_file, target_size_bytes, raw_size
            )

            # Compute metrics for JPEG
            jpeg_psnr, jpeg_ssim = self._compute_metrics(baseline_file, jpeg_file)

            # Compute metrics for JPEG2000
            j2k_psnr, j2k_ssim = self._compute_metrics(baseline_file, j2k_file)

            # Determine winner (higher SSIM wins, tie-break with PSNR)
            if j2k_ssim > jpeg_ssim or (abs(j2k_ssim - jpeg_ssim) < 0.001 and j2k_psnr > jpeg_psnr):
                winner = "jpeg2000"
            else:
                winner = "jpeg"

            result = {
                "target_size_bytes": target_size_bytes,
                "jpeg": {
                    "size_bytes": jpeg_size,
                    "psnr": round(jpeg_psnr, 2),
                    "ssim": round(jpeg_ssim, 4),
                    "quality_param": jpeg_q
                },
                "jpeg2000": {
                    "size_bytes": j2k_size,
                    "psnr": round(j2k_psnr, 2),
                    "ssim": round(j2k_ssim, 4),
                    "quality_param": j2k_level
                },
                "winner": winner
            }

            return result

        finally:
            # Clean up all temporary files
            self._cleanup(baseline_file)
            # Clean up any battle-related files
            for pattern in ["battle_jpeg_q*.jpg", "battle_j2k_l*.jp2", "battle_baseline_*.png"]:
                for f in self.shared_data_dir.glob(pattern):
                    try:
                        f.unlink(missing_ok=True)
                    except Exception:
                        pass


def get_ffmpeg_client() -> FFmpegClient:
    """Create a new FFmpeg client instance with current environment variables.

    This function reads environment variables at call time (not import time),
    so it works correctly when environment variables are set at container runtime.
    """
    return FFmpegClient()