"""JPEG encoding endpoint.

Provides Mini-JPEG encoding using services/mini_jpeg.py.
"""
from fastapi import APIRouter, UploadFile, File, Query, HTTPException
import numpy as np

from app.errors import public_error
from app.limits import MAX_JPEG_ENCODE_PIXELS, image_job, open_upload_image
from app.schemas import JPEGEncodeRequest, JPEGEncodeResponse
from services.color import ColorTranslator
from services.mini_jpeg import MiniJPEG, psnr

router = APIRouter(prefix="/jpeg", tags=["jpeg"])


def _load_image_grayscale(file: UploadFile) -> np.ndarray:
    """Load uploaded file as grayscale numpy array (Y channel)."""
    try:
        # Size and pixel limits checked before decoding (Ex 10, E)
        img = open_upload_image(file)
        # Mini-JPEG is pure Python (~42 us per pixel): cap the image so one
        # request cannot run for minutes (Ex 10, G)
        if img.width * img.height > MAX_JPEG_ENCODE_PIXELS:
            raise HTTPException(
                status_code=400,
                detail=f"Image too large for /jpeg/encode: "
                       f"max {MAX_JPEG_ENCODE_PIXELS / 1_000_000:g} MP")
        # Convert to RGB first if needed
        if img.mode != "RGB":
            img = img.convert("RGB")
        rgb_array = np.array(img)

        # Convert RGB -> YUV and extract Y channel
        ct = ColorTranslator(rgb_array)
        yuv = ct.rgb_to_yuv()
        y_channel = yuv[:, :, 0]

        return y_channel
    except HTTPException:
        raise
    except Exception as e:
        raise public_error(400, "Invalid image file", e)


def _crop_to_multiple_of_8(img: np.ndarray) -> np.ndarray:
    """Crop image dimensions to multiples of 8."""
    h, w = img.shape
    new_h = h - (h % 8)
    new_w = w - (w % 8)
    if new_h == 0 or new_w == 0:
        raise ValueError("Image too small after cropping to multiple of 8")
    return img[:new_h, :new_w]


# Plain `def` (not `async def`): FastAPI runs it in the threadpool, so the
# CPU work does not block the event loop (Ex 10, G)
@router.post("/encode", response_model=JPEGEncodeResponse)
@image_job
def jpeg_encode(
    file: UploadFile = File(..., description="Image file to encode"),
    quality_factor: int = Query(default=50, ge=1, le=100, description="JPEG quality factor (1-100)")
):
    """Encode image using Mini-JPEG pipeline.

    Converts to grayscale (Y channel), crops to multiple of 8,
    runs MiniJPEG encoding/decoding, computes PSNR.

    Args:
        file: Uploaded image file.
        quality_factor: JPEG quality factor 1-100 (default 50).

    Returns:
        JSON with size_rle_pairs, estimated_bytes, psnr, quality_factor.
    """
    # Load as grayscale Y channel
    y_channel = _load_image_grayscale(file)

    # The codec works on 8x8 blocks: smaller images are a client error (400),
    # not an unhandled ValueError (500) (Ex 10, E)
    if y_channel.shape[0] < 8 or y_channel.shape[1] < 8:
        raise HTTPException(status_code=400, detail="Image must be at least 8x8 pixels")

    # Crop to multiple of 8
    y_cropped = _crop_to_multiple_of_8(y_channel)

    # Run MiniJPEG
    decoded, size_rle_pairs = MiniJPEG(y_cropped, quality_factor)

    # Compute PSNR
    psnr_value = psnr(y_cropped, decoded)

    # Estimate bytes (~2 bytes per RLE pair: value + count)
    estimated_bytes = size_rle_pairs * 2

    return JPEGEncodeResponse(
        size_rle_pairs=size_rle_pairs,
        estimated_bytes=estimated_bytes,
        psnr=round(psnr_value, 2),
        quality_factor=quality_factor
    )