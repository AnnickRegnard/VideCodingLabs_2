"""DCT and quantization for JPEG coding.

This module provides:
- QY: Standard JPEG luminance quantization table
- DCTQuantization: Forward/inverse DCT, quantization, and dequantization
"""
import numpy as np
import scipy.fft


# Standard JPEG luminance quantization table (QY)
QY = np.array([
    [16, 11, 10, 16, 24,  40,  51,  61],
    [12, 12, 14, 19, 26,  58,  60,  55],
    [14, 13, 16, 24, 40,  57,  69,  56],
    [14, 17, 22, 29, 51,  87,  80,  62],
    [18, 22, 37, 56, 68, 109, 103,  77],
    [24, 35, 55, 64, 81, 104, 113,  92],
    [49, 64, 78, 87, 103, 121, 120, 101],
    [72, 92, 95, 98, 112, 100, 103,  99]
])


class DCTQuantization:
    """Encode and decode an 8x8 block with DCT, quantization, and dequantization."""

    def __init__(self, matrix=None):
        """Initialize with optional 8x8 block.

        Args:
            matrix: Optional 8x8 numpy array (e.g., image block).
        """
        self.matrix = matrix

    def DCT(self):
        """Forward DCT-II on 8x8 block with JPEG level shift (-128).

        Returns:
            numpy.ndarray: 8x8 DCT coefficient matrix.
        """
        block = self.matrix.astype(float) - 128.0
        dct = np.zeros((8, 8))
        for u in range(8):
            a = np.sqrt(1/8) if u == 0 else np.sqrt(2/8)
            for v in range(8):
                b = np.sqrt(1/8) if v == 0 else np.sqrt(2/8)
                for x in range(8):
                    for y in range(8):
                        dct[u][v] += a * b * block[x][y] * \
                            np.cos((np.pi / 8) * (x + 0.5) * u) * \
                            np.cos((np.pi / 8) * (y + 0.5) * v)
        return dct

    def inv_DCT(self, dct):
        """Inverse DCT using SciPy's orthonormal IDCT, then add back 128.

        Args:
            dct: 8x8 DCT coefficient matrix.

        Returns:
            numpy.ndarray: Reconstructed 8x8 block (0-255 range).
        """
        return scipy.fft.idctn(dct, norm='ortho') + 128.0

    def quantization(self, dct, qual_factor):
        """Quantize DCT coefficients using scaled JPEG Q-table.

        Args:
            dct: 8x8 DCT coefficient matrix.
            qual_factor: Quality factor (1-100, higher = better quality).

        Returns:
            numpy.ndarray: Quantized DCT coefficients (rounded integers).
        """
        if qual_factor < 50:
            S = 5000 / qual_factor
        else:
            S = 200 - 2 * qual_factor

        q_scaled = np.clip(np.round(QY * (S / 100)), 1, 255)
        return np.round(dct / q_scaled)

    def dequantize(self, dct_q, qual_factor):
        """Dequantize (approximate inverse of quantization).

        Args:
            dct_q: Quantized DCT coefficient matrix.
            qual_factor: Quality factor (1-100).

        Returns:
            numpy.ndarray: Dequantized DCT coefficients.
        """
        if qual_factor < 50:
            S = 5000 / qual_factor
        else:
            S = 200 - 2 * qual_factor

        q_scaled = np.clip(np.round(QY * (S / 100)), 1, 255)
        return np.round(dct_q * q_scaled)