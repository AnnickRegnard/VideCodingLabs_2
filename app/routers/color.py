"""Color conversion endpoints.

Provides RGB <-> YUV conversion using ColorTranslator from services.
"""
from fastapi import APIRouter, HTTPException
import numpy as np

from app.schemas import RGBToYUVRequest, RGBToYUVResponse
from services.color import ColorTranslator

router = APIRouter(prefix="/color", tags=["color"])


# Plain `def` (not `async def`): FastAPI runs it in the threadpool, so the
# CPU work does not block the event loop (Ex 10, G)
@router.post("/rgb-to-yuv", response_model=RGBToYUVResponse)
def rgb_to_yuv(request: RGBToYUVRequest):
    """Convert RGB pixel(s) to YUV using BT.601 coefficients.

    Accepts a single RGB pixel or a list of RGB pixels.
    Returns the corresponding YUV values.

    Args:
        request: RGBToYUVRequest with pixel(s) to convert.

    Returns:
        RGBToYUVResponse with list of YUV pixel dicts.
    """
    try:
        # Convert input to numpy array
        pixels = request.pixels
        if isinstance(pixels, dict):
            pixels = [pixels]

        # Create array of shape (N, 3)
        rgb_array = np.array(
            [[p.r, p.g, p.b] for p in pixels],
            dtype=np.uint8
        )

        # Reshape to (N, 1, 3) for ColorTranslator (expects H, W, 3)
        rgb_image = rgb_array.reshape(-1, 1, 3)

        # Convert using ColorTranslator
        ct = ColorTranslator(rgb_image)
        yuv_image = ct.rgb_to_yuv()

        # Extract YUV values
        yuv_pixels = yuv_image.reshape(-1, 3)
        result = [
            {"y": int(y), "u": int(u), "v": int(v)}
            for y, u, v in yuv_pixels
        ]

        return RGBToYUVResponse(pixels=result)

    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Conversion failed: {str(e)}")