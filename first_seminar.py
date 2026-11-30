"""S1 Compatibility Wrapper.

This module re-exports all S1 functionality from the new modular services package.
Existing S1 scripts (exercise3.py - exercise9.py) can continue to import from here
without any changes.
"""
# Re-export everything from services package for backwards compatibility
from services.color import ColorTranslator
from services.dct import QY, DCTQuantization
from services.huffman import Node, build_huffman_tree, generate_huffman_codes
from services.mini_jpeg import MiniJPEG, psnr
from services.dwt import DWT, ffmpeg_metric

# Make all symbols available at module level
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
]