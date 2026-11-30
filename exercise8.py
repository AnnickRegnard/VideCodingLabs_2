import os
import subprocess
import numpy as np
from PIL import Image
from first_seminar import ColorTranslator, DCTQuantization
from matplotlib import pyplot as plt


def MiniJPEG(image, qual_factor):
    '''
    Encode: 8x8 blocks -> DCT -> quantization -> zigzag -> RLE
    Decode: RLE -> inverse zigzag -> dequantization -> inverse DCT
    Returns the decoded image and the compressed size (number of RLE pairs).
    '''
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
            decoded[i:i+8, j:j+8] = codec.inv_DCT(codec.dequantize(dct_q_rec, qual_factor))

    return np.clip(np.round(decoded), 0, 255).astype(np.uint8), size


'''
Test for Exercise 8: 
The Y channel of amazonas.jpg is compressed with our MiniJPEG at QF 90, 50 and 10, 
and we print the size (RLE pairs) and the PSNR against the original. Then the same 
image is compressed with FFmpeg at q 2, 10 and 28 to compare, and with q 31 to get 
the hardest b/w compression.
'''

def psnr(original, compressed):
    mse = np.mean((original.astype(float) - compressed.astype(float)) ** 2)
    return 10 * np.log10(255 ** 2 / mse)


if __name__ == "__main__":
    # Y channel of the image, cropped to a multiple of 8
    img = np.asarray(Image.open("images/amazonas.jpg").convert("RGB"))
    y = ColorTranslator(img).rgb_to_yuv()[:, :, 0]
    y = y[:y.shape[0] - y.shape[0] % 8, :y.shape[1] - y.shape[1] % 8]
    Image.fromarray(y).save("images/amazonas_y.png")

    # Test Mini-JPEG with 3 quality factors
    for qf in [90, 50, 10]:
        decoded, size = MiniJPEG(y, qf)
        Image.fromarray(decoded).save(f"images/minijpeg_qf{qf}.png")
        print("Mini-JPEG QF", qf, "-> size:", size, "RLE pairs, PSNR:", psnr(y, decoded))

    # Test FFmpeg JPEG (-q:v from 2 = best to 31 = worst)
    # q = 31 is the hardest compression FFmpeg allows -> hardest b/w version
    for q in [2, 10, 28, 31]:
        out = f"images/ffmpeg_q{q}.jpg"
        subprocess.run(f"ffmpeg -y -i images/amazonas_y.png -q:v {q} {out}", shell=True)
        ff = np.asarray(Image.open(out).convert("L"))
        print("FFmpeg q", q, "-> size:", os.path.getsize(out), "bytes, PSNR:", psnr(y, ff))


    '''
    Results:
    Mini-JPEG QF 90 -> size: 1640345 RLE pairs, PSNR: 39.84560230969351
    Mini-JPEG QF 50 -> size: 762641 RLE pairs, PSNR: 33.799092694091065
    Mini-JPEG QF 10 -> size: 300790 RLE pairs, PSNR: 28.272746948762336
    vs.
    FFmpeg q 2 -> size: 1027901 bytes, PSNR: 41.62
    FFmpeg q 10 -> size: 308817 bytes, PSNR: 32.51
    FFmpeg q 28 -> size: 149799 bytes, PSNR: 28.29
    FFmpeg q 31 -> size: 141526 bytes, PSNR: 27.91

    Our MiniJPEG loses...
    Our size is in RLE pairs, so we have to count around 2 bytes per pair.
    For example, for the same PSNR (28.3 dB) FFmpeg q 28 needs 150 KB and we need approx. 600 KB. 
    This is because our RLE stores a count for every value, even when it only appears once, 
    and we didn't use the Huffman coding.
    '''

    # Visualize the FFmpeg b/w version with the hardest compression (q 31) vs. the original image:
    fig, axes = plt.subplots(1, 2, figsize=(12, 6))
    axes[0].imshow(y, cmap="gray")
    axes[0].set_title("Original Y")
    axes[1].imshow(Image.open("images/ffmpeg_q31.jpg"), cmap="gray")
    axes[1].set_title("FFmpeg q 31")
    plt.show()

    '''
    Zooming in, the 8x8 blocks are clearly visible in the water and in the dark areas of the trees,
    the texture of the leaves is lost, but the big shapes (trees, boat, person) are still easy to 
    recognize because JPEG keeps the low frequencies.
    '''