"""Services package for S1 video coding functionality.

This package provides modular access to all S1 components:
- color: ColorTranslator (RGB↔YUV, resize, zigzag, RLE, Huffman frequencies)
- dct: QY table and DCTQuantization (DCT, quantization, dequantization)
- huffman: Node, build_huffman_tree, generate_huffman_codes
- mini_jpeg: MiniJPEG and psnr
- dwt: DWT and ffmpeg_metric
- ffmpeg_client: FFmpegClient for distributed FFmpeg processing
"""
from services.color import ColorTranslator
from services.dct import QY, DCTQuantization
from services.huffman import Node, build_huffman_tree, generate_huffman_codes
from services.mini_jpeg import MiniJPEG, psnr
from services.dwt import DWT, ffmpeg_metric
from services.ffmpeg_client import FFmpegClient, get_ffmpeg_client

__all__ = [
    "ColorTranslator",
    "QY",
    "DCTQuantization",
    "Node",
    "build_huffman_tree",
    "generate_huffman_codes",
    "MiniJPEG",
    "psnr",
    "DWT",
    "ffmpeg_metric",
    "FFmpegClient",
    "get_ffmpeg_client",
]