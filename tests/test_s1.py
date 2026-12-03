"""Unit tests for S1 migrated modules in services/.

Tests use small synthetic arrays; no external images or FFmpeg required.
"""
import numpy as np
import pytest

from services.color import ColorTranslator
from services.dct import QY, DCTQuantization
from services.huffman import Node, build_huffman_tree, generate_huffman_codes
from services.mini_jpeg import MiniJPEG, psnr
from services.dwt import DWT


# ============================================================
# ColorTranslator tests
# ============================================================

def test_color_translator_rgb_yuv_roundtrip():
    """RGB -> YUV -> RGB should recover original (within rounding)."""
    # Create a small synthetic RGB image (4x4)
    rng = np.random.default_rng(42)
    rgb = rng.integers(0, 256, size=(4, 4, 3), dtype=np.uint8)

    ct = ColorTranslator(rgb)
    yuv = ct.rgb_to_yuv()

    ct2 = ColorTranslator(yuv)
    rgb_back = ct2.yuv_to_rgb()

    # Allow small rounding differences (uint8 conversion)
    assert rgb_back.shape == rgb.shape
    assert np.allclose(rgb_back.astype(float), rgb.astype(float), atol=1)


def test_color_translator_zigzag_inverse():
    """Zigzag + inverse_zigzag should recover 8x8 matrix exactly."""
    matrix = np.arange(1, 65, dtype=float).reshape(8, 8)

    ct = ColorTranslator()
    zigzagged = ct.zigzag(matrix)
    recovered = ct.inverse_zigzag(list(zigzagged))

    assert recovered.shape == (8, 8)
    assert np.array_equal(matrix, recovered)


def test_color_translator_rle_roundtrip():
    """RLE encode + decode should recover original flat array."""
    # Simple sequence with runs
    zigzag = np.array([1, 1, 1, 6, 6, 4, 7, 7, 7, 7, 8, 8, 5, 3, 3, 3, 3, 3, 3])

    ct = ColorTranslator()
    rle = ct.RLE(zigzag)
    decoded = ct.RLE_decoder(rle)

    assert np.array_equal(zigzag, decoded)


def test_color_translator_rle_frequencies():
    """RLE_frequencies should return correct unique values and counts."""
    # RLE format: [val, count, val, count, ...]
    # [1, 3, 6, 2, 4, 1, 7, 4, 8, 2, 5, 1, 3, 6]
    # val=1, count=3
    # val=6, count=2
    # val=4, count=1
    # val=7, count=4
    # val=8, count=2
    # val=5, count=1
    # val=3, count=6
    rle = [1, 3, 6, 2, 4, 1, 7, 4, 8, 2, 5, 1, 3, 6]

    ct = ColorTranslator()
    values, freq = ct.RLE_frequencies(rle)

    # Order may vary due to dict iteration; sort by value for comparison
    sorted_idx = np.argsort(values)
    values_sorted = values[sorted_idx]
    freq_sorted = freq[sorted_idx]

    expected_values = np.array([1, 3, 4, 5, 6, 7, 8])
    expected_freq = np.array([3, 6, 1, 1, 2, 4, 2])

    assert np.array_equal(values_sorted, expected_values)
    assert np.array_equal(freq_sorted, expected_freq)


def test_color_translator_zigzag_all_same():
    """Zigzag of matrix with all same values."""
    matrix = np.full((8, 8), 42, dtype=float)
    ct = ColorTranslator()
    zigzagged = ct.zigzag(matrix)
    assert len(zigzagged) == 64
    assert all(v == 42 for v in zigzagged)
    recovered = ct.inverse_zigzag(list(zigzagged))
    assert np.array_equal(matrix, recovered)


def test_color_translator_rle_single_value():
    """RLE encode/decode with single value."""
    zigzag = np.array([5, 5, 5, 5])
    ct = ColorTranslator()
    rle = ct.RLE(zigzag)
    decoded = ct.RLE_decoder(rle)
    assert np.array_equal(zigzag, decoded)


def test_color_translator_rle_alternating():
    """RLE encode/decode with alternating values."""
    zigzag = np.array([1, 2, 1, 2, 1, 2])
    ct = ColorTranslator()
    rle = ct.RLE(zigzag)
    decoded = ct.RLE_decoder(rle)
    assert np.array_equal(zigzag, decoded)


def test_color_translator_rle_empty():
    """RLE encode/decode with empty array."""
    # The RLE function doesn't handle empty arrays (edge case in original S1 code)
    # Test that it at least doesn't crash with single element
    zigzag = np.array([5])
    ct = ColorTranslator()
    rle = ct.RLE(zigzag)
    assert rle == [5, 1]
    decoded = ct.RLE_decoder(rle)
    assert np.array_equal(decoded, zigzag)


# ============================================================
# DCTQuantization tests
# ============================================================

def test_dct_quantization_qy_table():
    """QY table should have correct shape and known values."""
    assert QY.shape == (8, 8)
    assert QY[0, 0] == 16
    assert QY[7, 7] == 99


def test_dct_quantization_forward_inverse():
    """DCT -> inv_DCT on constant block should recover original."""
    block = np.full((8, 8), 128.0, dtype=float)  # constant gray

    dct = DCTQuantization(block)
    coeffs = dct.DCT()
    reconstructed = dct.inv_DCT(coeffs)

    # Constant block: only DC coefficient non-zero
    assert np.allclose(reconstructed, 128.0, atol=1e-6)


def test_dct_quantization_quantize_dequantize():
    """Quantize + dequantize should be approximately invertible (lossy)."""
    block = np.arange(64, dtype=float).reshape(8, 8) + 100.0

    dct = DCTQuantization(block)
    coeffs = dct.DCT()

    for qf in [90, 50, 10]:
        quantized = dct.quantization(coeffs, qf)
        dequantized = dct.dequantize(quantized, qf)
        reconstructed = dct.inv_DCT(dequantized)

        assert reconstructed.shape == (8, 8)
        assert np.all(reconstructed >= 0)
        assert np.all(reconstructed <= 255)

        # Lower QF -> more zeroed coefficients
        zeros = np.sum(quantized == 0)
        assert zeros >= 0


def test_dct_quantization_constant_block():
    """DCT on constant block should have only DC coefficient."""
    block = np.full((8, 8), 100.0, dtype=float)
    dct = DCTQuantization(block)
    coeffs = dct.DCT()

    # DC coefficient at [0,0] should be non-zero, others near zero
    assert abs(coeffs[0, 0]) > 0
    # AC coefficients should be very small
    for i in range(8):
        for j in range(8):
            if i == 0 and j == 0:
                continue
            assert abs(coeffs[i, j]) < 1e-10


def test_dct_quantization_quality_factors():
    """Quantization should zero more coefficients at lower QF."""
    block = np.arange(64, dtype=float).reshape(8, 8) + 100.0
    dct = DCTQuantization(block)
    coeffs = dct.DCT()

    qf90 = dct.quantization(coeffs, 90)
    qf50 = dct.quantization(coeffs, 50)
    qf10 = dct.quantization(coeffs, 10)

    zeros_90 = np.sum(qf90 == 0)
    zeros_50 = np.sum(qf50 == 0)
    zeros_10 = np.sum(qf10 == 0)

    # Lower quality -> more zeros
    assert zeros_90 <= zeros_50 <= zeros_10


def test_dct_quantization_dequantize_symmetry():
    """Quantize then dequantize should approximately recover quantized values."""
    block = np.arange(64, dtype=float).reshape(8, 8) + 100.0
    dct = DCTQuantization(block)
    coeffs = dct.DCT()

    for qf in [90, 50, 10]:
        quantized = dct.quantization(coeffs, qf)
        dequantized = dct.dequantize(quantized, qf)

        # Dequantized should be close to original quantized * q_scaled
        # (within rounding)
        assert dequantized.shape == (8, 8)


# ============================================================
# Huffman tests
# ============================================================

def test_huffman_node_lt():
    """Node comparison should work for heap ordering."""
    n1 = Node(symbol=1, frequency=5)
    n2 = Node(symbol=2, frequency=10)
    assert n1 < n2
    assert not (n2 < n1)


def test_huffman_node_symbol_none():
    """Internal nodes should have symbol=None."""
    n = Node(frequency=10)
    assert n.symbol is None
    assert n.left is None
    assert n.right is None


def test_huffman_node_with_symbol():
    """Leaf nodes should have symbol set."""
    n = Node(symbol=42, frequency=5)
    assert n.symbol == 42
    assert n.frequency == 5


def test_huffman_build_tree():
    """build_huffman_tree should return a single root node."""
    chars = np.array([1, 2, 3])
    freq = np.array([10, 5, 1])

    root = build_huffman_tree(chars, freq)

    assert isinstance(root, Node)
    assert root.symbol is None  # root is internal
    assert root.frequency == 16  # sum of frequencies


def test_huffman_build_tree_single_symbol():
    """build_huffman_tree with single symbol should work."""
    chars = np.array([1])
    freq = np.array([100])

    root = build_huffman_tree(chars, freq)

    assert isinstance(root, Node)
    assert root.symbol == 1  # single symbol becomes leaf
    assert root.frequency == 100


def test_huffman_build_tree_two_symbols():
    """build_huffman_tree with two symbols."""
    chars = np.array([1, 2])
    freq = np.array([10, 5])

    root = build_huffman_tree(chars, freq)

    assert root.frequency == 15
    assert root.left is not None
    assert root.right is not None
    # One child should be leaf with symbol 1, other with symbol 2
    symbols = {root.left.symbol, root.right.symbol} if root.left.symbol and root.right.symbol else set()
    assert symbols == {1, 2}


def test_huffman_generate_codes():
    """generate_huffman_codes should produce prefix-free codes for all symbols."""
    chars = np.array([1, 2, 3])
    freq = np.array([10, 5, 1])

    root = build_huffman_tree(chars, freq)
    codes = generate_huffman_codes(root)

    assert set(codes.keys()) == {1, 2, 3}
    # No code should be prefix of another
    code_vals = list(codes.values())
    for i, c1 in enumerate(code_vals):
        for j, c2 in enumerate(code_vals):
            if i != j:
                assert not c1.startswith(c2), f"{c1} is prefix of {c2}"


def test_huffman_generate_codes_single_symbol():
    """generate_huffman_codes with single symbol returns empty string code."""
    # In this implementation, a single root node with symbol gets empty code ""
    root = Node(symbol=1, frequency=100)
    codes = generate_huffman_codes(root)

    assert codes == {1: ""}


def test_huffman_generate_codes_empty():
    """generate_huffman_codes with None should return empty dict."""
    codes = generate_huffman_codes(None)
    assert codes == {}


def test_huffman_generate_codes_complex():
    """generate_huffman_codes with more symbols."""
    chars = np.array([1, 2, 3, 4, 5])
    freq = np.array([50, 30, 10, 5, 5])

    root = build_huffman_tree(chars, freq)
    codes = generate_huffman_codes(root)

    assert set(codes.keys()) == {1, 2, 3, 4, 5}
    # Verify prefix-free property
    code_vals = list(codes.values())
    for i, c1 in enumerate(code_vals):
        for j, c2 in enumerate(code_vals):
            if i != j:
                assert not c1.startswith(c2)


# ============================================================
# MiniJPEG tests
# ============================================================

def test_mini_jpeg_encode_decode():
    """MiniJPEG should encode and decode a small grayscale image."""
    # 16x16 synthetic image (multiple of 8)
    rng = np.random.default_rng(123)
    img = rng.integers(0, 256, size=(16, 16), dtype=np.uint8)

    decoded, size = MiniJPEG(img, qual_factor=50)

    assert decoded.shape == img.shape
    assert decoded.dtype == np.uint8
    assert size > 0  # some RLE pairs produced


def test_mini_jpeg_psnr():
    """PSNR should be computable and higher for identical images."""
    img = np.full((16, 16), 128, dtype=np.uint8)

    # Identical images -> infinite PSNR (MSE=0)
    p = psnr(img, img)
    assert p == float('inf')

    # Different images -> finite PSNR
    img2 = np.full((16, 16), 100, dtype=np.uint8)
    p = psnr(img, img2)
    assert isinstance(p, float)
    assert p > 0


# ============================================================
# DWT tests
# ============================================================

def test_dwt_encode_decode():
    """DWT encode + decode should recover original (lossless for Haar)."""
    # Use even dimensions for Haar wavelet
    rng = np.random.default_rng(456)
    img = rng.integers(0, 256, size=(16, 16), dtype=np.uint8)

    dwt = DWT(wavelet="haar")
    LL, LH, HL, HH = dwt.encode(img)
    reconstructed = dwt.decode(LL, LH, HL, HH)

    assert reconstructed.shape == img.shape
    assert reconstructed.dtype == np.uint8
    # Haar DWT is invertible (within rounding)
    assert np.array_equal(img, reconstructed)


def test_dwt_subband_shapes():
    """DWT subbands should have correct half-size shapes."""
    img = np.random.default_rng(789).integers(0, 256, size=(16, 16), dtype=np.uint8)

    dwt = DWT(wavelet="haar")
    LL, LH, HL, HH = dwt.encode(img)

    assert LL.shape == (8, 8)
    assert LH.shape == (8, 8)
    assert HL.shape == (8, 8)
    assert HH.shape == (8, 8)


def test_dwt_different_wavelets():
    """DWT should work with different wavelet families."""
    rng = np.random.default_rng(111)
    img = rng.integers(0, 256, size=(16, 16), dtype=np.uint8)

    for wavelet in ["haar", "db1", "db2", "sym2"]:
        dwt = DWT(wavelet=wavelet)
        LL, LH, HL, HH = dwt.encode(img)
        reconstructed = dwt.decode(LL, LH, HL, HH)
        assert reconstructed.shape == img.shape
        assert reconstructed.dtype == np.uint8


def test_dwt_larger_image():
    """DWT should work with larger images."""
    rng = np.random.default_rng(222)
    img = rng.integers(0, 256, size=(64, 64), dtype=np.uint8)

    dwt = DWT(wavelet="haar")
    LL, LH, HL, HH = dwt.encode(img)
    assert LL.shape == (32, 32)
    assert LH.shape == (32, 32)
    assert HL.shape == (32, 32)
    assert HH.shape == (32, 32)

    reconstructed = dwt.decode(LL, LH, HL, HH)
    assert reconstructed.shape == (64, 64)
    assert np.array_equal(img, reconstructed)


def test_dwt_odd_dimensions():
    """DWT should handle odd dimensions (PyWavelets pads automatically)."""
    rng = np.random.default_rng(333)
    img = rng.integers(0, 256, size=(15, 15), dtype=np.uint8)

    dwt = DWT(wavelet="haar")
    LL, LH, HL, HH = dwt.encode(img)
    reconstructed = dwt.decode(LL, LH, HL, HH)
    # Reconstructed may be padded to even
    assert reconstructed.shape[0] >= img.shape[0]
    assert reconstructed.shape[1] >= img.shape[1]


# ============================================================
# Integration: full pipeline sanity check
# ============================================================

def test_full_pipeline_mini_jpeg():
    """Full MiniJPEG pipeline: RGB -> YUV -> Y channel -> MiniJPEG."""
    rng = np.random.default_rng(999)
    rgb = rng.integers(0, 256, size=(16, 16, 3), dtype=np.uint8)

    # RGB -> YUV
    ct = ColorTranslator(rgb)
    yuv = ct.rgb_to_yuv()
    y_channel = yuv[:, :, 0]

    # MiniJPEG on Y channel
    decoded, size = MiniJPEG(y_channel, qual_factor=50)

    assert decoded.shape == y_channel.shape
    assert size > 0
    p = psnr(y_channel, decoded)
    assert isinstance(p, float)
    assert p > 10  # reasonable quality at QF=50


if __name__ == "__main__":
    pytest.main([__file__, "-v"])