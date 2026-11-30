import numpy as np
from first_seminar import DCTQuantization

'''
Test for Exercise 6: 
the 8x8 example block is transformed with our DCT, quantized and dequantized 
with quality factors of 90, 50 and 10, and then reconstructed with the inverse 
DCT to compare the zeroed coefficients and the Mean Square Error (MSE).
'''

# 8x8 test block
block_8x8 = np.array([
    [52, 55, 61, 66, 70, 61, 64, 73],
    [63, 59, 55, 90, 109, 85, 69, 72],
    [62, 59, 68, 113, 144, 104, 66, 73],
    [63, 58, 71, 122, 154, 106, 70, 69],
    [67, 61, 68, 104, 126, 88, 68, 70],
    [79, 65, 60, 70, 77, 68, 58, 75],
    [85, 71, 64, 59, 55, 61, 65, 83],
    [87, 79, 69, 68, 65, 76, 78, 94]
], dtype=float)

dct_quantizer = DCTQuantization(block_8x8)

# 1. Apply forward DCT-II
dct_block = dct_quantizer.DCT()

# 2. Compare different Quality Factors (high, medium, low)
print("\n--------------------------")
for qf in [90, 50, 10]:
    print("QUALITY FACTOR = ", qf)
    print("-------------------------")

    # Quantize and dequantize
    dct_q = dct_quantizer.quantization(dct_block, qf)
    dct_deq = dct_quantizer.dequantize(dct_q, qf)

    # Reconstruct block with Inverse DCT
    reconstructed = dct_quantizer.inv_DCT(dct_deq)

    # Count zeroed coefficients
    zeros_count = np.sum(dct_q == 0)
    mse = np.mean((block_8x8 - reconstructed) ** 2)

    print("Quantized matrix (DCT_q):")
    print(dct_q.astype(int))
    print(f"\nZeroed coefficients: ", zeros_count, "/ 64")
    print(f"MSE after IDCT: ", mse)
    print("\nReconstructed block:")
    print(reconstructed.astype(int))
    print("\n-------------------------")

'''
As quality goes down, the high-frequency coefficients are the first to become zero. 
With QF 90 we get 35 zeros, with 50 we get 44 and with 10 we get 57, so only the top 
left corner is left. The Mean Square Error also goes up a lot (6.35 -> 35.77 -> 175.36) 
because we lose the fine detail of the block.
'''