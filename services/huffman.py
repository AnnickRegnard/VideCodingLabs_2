"""Huffman coding for JPEG entropy coding.

This module provides:
- Node: Huffman tree node class
- build_huffman_tree: Build Huffman tree from symbols and frequencies
- generate_huffman_codes: Generate prefix-free codes from Huffman tree
"""
import heapq


class Node:
    """Huffman tree node.

    Attributes:
        symbol: The symbol this node represents (None for internal nodes).
        frequency: Frequency/count of the symbol.
        left: Left child node.
        right: Right child node.
    """

    def __init__(self, symbol=None, frequency=None):
        """Initialize a Huffman tree node.

        Args:
            symbol: The symbol (e.g., DCT coefficient value). None for internal nodes.
            frequency: Frequency of the symbol.
        """
        self.symbol = symbol
        self.frequency = frequency
        self.left = None
        self.right = None

    def __lt__(self, other):
        """Compare nodes by frequency for heap ordering."""
        return self.frequency < other.frequency


def build_huffman_tree(chars, freq):
    """Build Huffman tree from symbols and frequencies using min-heap.

    Args:
        chars: Array of symbols (e.g., unique DCT coefficient values).
        freq: Array of corresponding frequencies.

    Returns:
        Node: Root of the Huffman tree.
    """
    pq = [Node(c, f) for c, f in zip(chars, freq)]
    heapq.heapify(pq)

    while len(pq) > 1:
        left = heapq.heappop(pq)
        right = heapq.heappop(pq)
        merged = Node(frequency=left.frequency + right.frequency)
        merged.left = left
        merged.right = right
        heapq.heappush(pq, merged)

    return pq[0]


def generate_huffman_codes(node, code="", huffman_codes=None):
    """Traverse Huffman tree to generate prefix-free codes for each symbol.

    Args:
        node: Current node in Huffman tree.
        code: Current code string (used in recursion).
        huffman_codes: Dictionary to accumulate codes (used in recursion).

    Returns:
        dict: Mapping from symbol to Huffman code string.
    """
    if huffman_codes is None:
        huffman_codes = {}
    if node is not None:
        if node.symbol is not None:
            huffman_codes[node.symbol] = code
        generate_huffman_codes(node.left, code + "0", huffman_codes)
        generate_huffman_codes(node.right, code + "1", huffman_codes)
    return huffman_codes