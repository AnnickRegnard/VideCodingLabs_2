import numpy as np
from PIL import Image
from matplotlib import pyplot as plt
from first_seminar import ColorTranslator

"""
Test for Exercise 2:
Converts an image RGB -> YUV -> RGB with ColorTranslator, shows the
YUV channels and the reconstructed image, and checks whether the
round trip returns exactly the original values or not.
"""

path = 'images/'
img = np.asarray(Image.open(path+"amazonas.jpg"))

c1 = ColorTranslator(img)
yuv = c1.rgb_to_yuv()

c2 = ColorTranslator(yuv)
rgb = c2.yuv_to_rgb()

fig, axes = plt.subplots(2, 3, figsize=(14, 8))

axes[0, 0].imshow(img)
axes[0, 0].set_title("Original RGB")
axes[0, 0].axis("off")

axes[0, 1].imshow(rgb)
axes[0, 1].set_title("Reconstructed RGB")
axes[0, 1].axis("off")

axes[0, 2].axis("off")

axes[1, 0].imshow(yuv[:, :, 0], cmap='gray')
axes[1, 0].set_title("Y")
axes[1, 0].axis("off")

axes[1, 1].imshow(yuv[:, :, 1], cmap='gray')
axes[1, 1].set_title("U")
axes[1, 1].axis("off")

axes[1, 2].imshow(yuv[:, :, 2], cmap='gray')
axes[1, 2].set_title("V")
axes[1, 2].axis("off")

plt.tight_layout()
plt.show()


# Round trip: RGB → YUV → RGB. Do you get exactly the same values? If not, why not?

print("\nExactly the same values?", np.array_equal(img, rgb))
# result -> False

# Round-trip RGB -> YUV -> RGB isn't returning the same values due to:
# - Rounded BT.601 coefficients (3 decimals)
# - Integer clipping to uint8 [0, 255]
# - Floating-point precision limits