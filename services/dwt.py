"""Discrete Wavelet Transform (DWT) for JPEG2000 comparison.

This module provides:
- DWT: Encode/decode grayscale image using PyWavelets DWT
- ffmpeg_metric: Compute PSNR/SSIM using FFmpeg filters
"""
import subprocess
import numpy as np
import pywt


class DWT:
    """Encode and decode a grayscale image with the DWT (PyWavelets)."""

    def __init__(self, wavelet="haar"):
        """Initialize DWT with specified wavelet.

        Args:
            wavelet: Wavelet family name (default: "haar").
        """
        self.wavelet = wavelet

    def encode(self, image):
        """Perform 2D DWT on grayscale image.

        Args:
            image: 2D numpy array (grayscale).

        Returns:
            tuple: (LL, LH, HL, HH) subbands.
        """
        LL, (LH, HL, HH) = pywt.dwt2(image.astype(float), self.wavelet)
        return LL, LH, HL, HH

    def decode(self, LL, LH, HL, HH):
        """Reconstruct image from DWT subbands using inverse DWT.

        Args:
            LL: Low-low subband.
            LH: Low-high subband.
            HL: High-low subband.
            HH: High-high subband.

        Returns:
            numpy.ndarray: Reconstructed image as uint8.
        """
        image = pywt.idwt2((LL, (LH, HL, HH)), self.wavelet)
        return np.clip(np.round(image), 0, 255).astype(np.uint8)


def ffmpeg_metric(metric, compressed, original):
    """Run the FFmpeg psnr or ssim filter and return its average value.

    Args:
        metric: "psnr" or "ssim".
        compressed: Path to compressed image.
        original: Path to original image.

    Returns:
        float: Average metric value, or None if parsing fails.
    """
    cmd = f"ffmpeg -i {compressed} -i {original} -lavfi {metric} -f null -"
    res = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    key = "average:" if metric == "psnr" else "All:"
    for line in res.stderr.splitlines():
        if "Parsed_" + metric in line:
            return float(line.split(key)[1].split()[0])
    return None