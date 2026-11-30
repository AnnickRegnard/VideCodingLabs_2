"""Mini-JPEG implementation for educational purposes.

This module provides:
- MiniJPEG: Encode/decode grayscale image using DCT, quantization, zigzag, RLE
- psnr: Peak Signal-to-Noise Ratio computation
"""
import numpy as np
from services.color import ColorTranslator
from services.dct import DCTQuantization


def MiniJPEG(image, qual_factor):
    """Encode/decode grayscale image with simplified JPEG pipeline.

    Encode: 8x8 blocks -> DCT -> quantization -> zigzag -> RLE
    Decode: RLE -> inverse zigzag -> dequantization -> inverse DCT

    Args:
        image: 2D numpy array (grayscale), dimensions multiple of 8.
        qual_factor: Quality factor (1-100, higher = better quality).

    Returns:
        tuple: (decoded_image, compressed_size)
            - decoded_image: Reconstructed image as uint8 array.
            - compressed_size: Number of RLE pairs (approximate compressed size).
    """
    translator = ColorTranslator()
    h, w = image.shape
    decoded = np.zeros((h, w))
    size = 0

    for i in range(0, h, 8):
        for j in range(0, w, 8):
            codec = DCTQuantization(image[i:i+8, j:j+8])

            # Encode
            dct_q = codec.quantization(codec.DCT(), qual_factor)
            zigzagged = translator.zigzag(dct_q)
            rle = translator.RLE(zigzagged)
            size += len(rle) // 2  # each (value, count) pair

            # Decode
            zigzag_rec = list(translator.RLE_decoder(rle))
            dct_q_rec = translator.inverse_zigzag(zigzag_rec)
            decoded[i:i+8, j:j+8] = codec.inv_DCT(
                codec.dequantize(dct_q_rec, qual_factor)
            )

    return np.clip(np.round(decoded), 0, 255).astype(np.uint8), size


def psnr(original, compressed):
    """Compute Peak Signal-to-Noise Ratio (PSNR) between two images.

    Args:
        original: Reference image as numpy array.
        compressed: Compressed/reconstructed image as numpy array.

    Returns:
        float: PSNR in dB.
    """
    mse = np.mean((original.astype(float) - compressed.astype(float)) ** 2)
    if mse == 0:
        return float('inf')
    return 10 * np.log10(255 ** 2 / mse)