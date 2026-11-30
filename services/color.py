"""Color space conversion and image processing utilities.

This module provides the ColorTranslator class for:
- RGB ↔ YUV conversion (BT.601 coefficients)
- Image resizing via FFmpeg
- Zigzag scanning for DCT coefficients
- Run-length encoding (RLE) and decoding
- RLE frequency computation for Huffman coding
"""
import subprocess
import numpy as np


class ColorTranslator:
    """Handle color space conversions and image preprocessing for JPEG coding."""

    def __init__(self, picture=None):
        """Initialize with optional image array.

        Args:
            picture: Optional numpy array of shape (H, W, 3) in RGB or YUV format.
        """
        self.picture = picture

    def rgb_to_yuv(self):
        """Convert RGB to YUV using BT.601 coefficients.

        Returns:
            numpy.ndarray: Image in YUV format, shape (H, W, 3), dtype uint8.
        """
        R = self.picture[:, :, 0].astype(float)
        G = self.picture[:, :, 1].astype(float)
        B = self.picture[:, :, 2].astype(float)

        # BT.601 conversion with offset
        Y = 0.257 * R + 0.504 * G + 0.098 * B + 16
        U = -0.148 * R - 0.291 * G + 0.439 * B + 128
        V = 0.439 * R - 0.368 * G - 0.071 * B + 128

        picture_yuv = np.dstack((Y, U, V))
        return np.clip(np.round(picture_yuv), 0, 255).astype(np.uint8)

    def yuv_to_rgb(self):
        """Convert YUV back to RGB (inverse of rgb_to_yuv).

        Returns:
            numpy.ndarray: Image in RGB format, shape (H, W, 3), dtype uint8.
        """
        Y = self.picture[:, :, 0].astype(float)
        U = self.picture[:, :, 1].astype(float)
        V = self.picture[:, :, 2].astype(float)

        # Inverse BT.601 conversion
        B = 1.164 * (Y - 16) + 2.018 * (U - 128)
        G = 1.164 * (Y - 16) - 0.813 * (V - 128) - 0.391 * (U - 128)
        R = 1.164 * (Y - 16) + 1.596 * (V - 128)

        picture_rgb = np.dstack((R, G, B))
        return np.clip(np.round(picture_rgb), 0, 255).astype(np.uint8)

    def resize(self, scale, img_path, exit_path):
        """Downscale image by factor using FFmpeg (bicubic by default).

        Args:
            scale: Integer downscale factor (e.g., 8 for 1/8 size).
            img_path: Path to input image.
            exit_path: Directory for output image.
        """
        cmd = (
            f'ffmpeg -y -i {img_path} '
            f'-vf "scale=iw/{scale}:ih/{scale}" '
            f'"{exit_path}/image_scaled_by_{scale}.jpg"'
        )
        subprocess.run(cmd, check=True, shell=True)

    def zigzag(self, matrix):
        """Zigzag scan 8x8 matrix -> list of 64 values (low-to-high frequency order).

        Args:
            matrix: 8x8 numpy array.

        Returns:
            list: 64 values in zigzag order.
        """
        rows, columns = matrix.shape
        solution = [[] for _ in range(rows + columns - 1)]
        for i in range(rows):
            for j in range(columns):
                s = i + j
                if s % 2 == 0:
                    solution[s].insert(0, matrix[i][j])  # upward diagonal
                else:
                    solution[s].append(matrix[i][j])     # downward diagonal

        # Join all the diagonals into one list of 64 values
        result = []
        for diagonal in solution:
            result.extend(diagonal)
        return result

    def inverse_zigzag(self, zigzag):
        """Reconstruct 8x8 matrix from flat zigzag-ordered list.

        Args:
            zigzag: List of 64 values in zigzag order.

        Returns:
            numpy.ndarray: Reconstructed 8x8 matrix.
        """
        matrix = np.zeros((8, 8))
        # keep track of what diagonal we are on and in what direction we are going
        direction = 1  # 0 is going down a diagonal and 1 is up a diagonal
        diagonal_num = 0

        while len(zigzag) != 0:  # while the zigzag array is not empty
            # fill the matrix values of the current diagonal
            for i in range(8):
                for j in range(8):
                    if i + j == diagonal_num:  # if the diagonal corresponds to the one we are currently on
                        if direction == 0:  # downwards
                            matrix[i][j] = zigzag.pop(0)  # fill from the top of the diagonal
                        elif direction == 1:  # upwards
                            matrix[j][i] = zigzag.pop(0)  # start filling from the bottom of the diagonal

            diagonal_num += 1  # move to the next diagonal
            direction = 1 - direction  # change directions
        return matrix

    def RLE(self, zigzag):
        """Run-length encode a flat list: [val, count, val, count, ...].

        Args:
            zigzag: List of values (e.g., quantized DCT coefficients in zigzag order).

        Returns:
            list: RLE encoded as [value, count, value, count, ...].
        """
        rle = []
        count = 1
        for i in range(1, len(zigzag)):
            if zigzag[i] == zigzag[i - 1]:
                count += 1
            else:
                rle.append(zigzag[i - 1])
                rle.append(count)
                count = 1
        rle.append(zigzag[-1])
        rle.append(count)
        return rle

    def RLE_decoder(self, rle):
        """Decode RLE list back to flat array.

        Args:
            rle: List in format [value, count, value, count, ...].

        Returns:
            numpy.ndarray: Decoded flat array.
        """
        decoded = []
        for i in range(1, len(rle), 2):
            value = rle[i - 1]
            count = rle[i]
            decoded.extend([value] * count)
        return np.array(decoded)

    def RLE_frequencies(self, rle):
        """Compute symbol frequencies from RLE output for Huffman coding.

        Args:
            rle: List in format [value, count, value, count, ...].

        Returns:
            tuple: (values, frequencies) as numpy arrays.
        """
        counts = {}
        for i in range(1, len(rle), 2):
            val = rle[i - 1]
            cnt = rle[i]
            counts[val] = counts.get(val, 0) + cnt
        values = np.array(list(counts.keys()))
        freq = np.array(list(counts.values()))
        return values, freq