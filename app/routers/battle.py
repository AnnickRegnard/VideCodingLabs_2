"""JPEG vs JPEG2000 battle endpoint.

Compares JPEG and JPEG2000 compression at a target file size.
"""
from fastapi import APIRouter, UploadFile, File, Query, HTTPException
import numpy as np

from app.errors import public_error
from app.limits import image_job, open_upload_image
from app.schemas import BattleResponse
from services.ffmpeg_client import get_ffmpeg_client

router = APIRouter(prefix="/battle", tags=["battle"])


def _load_image(file: UploadFile) -> np.ndarray:
    """Load uploaded file as RGB numpy array."""
    try:
        # Size and pixel limits checked before decoding (Ex 10, E)
        img = open_upload_image(file)
        # Convert to RGB if needed
        if img.mode != "RGB":
            img = img.convert("RGB")
        return np.array(img)
    except HTTPException:
        raise
    except Exception as e:
        raise public_error(400, "Invalid image file", e)


# Plain `def` (not `async def`): FastAPI runs it in the threadpool, so the
# CPU work does not block the event loop (Ex 10, G)
@router.post("", response_model=BattleResponse)
@image_job
def battle(
    file: UploadFile = File(..., description="Image file to compress"),
    target_size_bytes: int = Query(..., gt=0, description="Target file size in bytes")
):
    """Run JPEG vs JPEG2000 compression battle.

    Compresses the uploaded image with both JPEG and JPEG2000
    targeting the specified file size, then compares PSNR and SSIM.

    Args:
        file: Uploaded image file.
        target_size_bytes: Target compressed file size in bytes.

    Returns:
        Battle results with metrics for both codecs and winner.
    """
    # Load image
    img_array = _load_image(file)

    # Get FFmpeg client
    ffmpeg_client = get_ffmpeg_client()

    # Check if FFmpeg service is available
    if not ffmpeg_client.is_available():
        raise HTTPException(
            status_code=503,
            detail="FFmpeg service not available. Set FFMPEG_SERVICE_URL to enable battle endpoint."
        )

    try:
        result = ffmpeg_client.battle(img_array, target_size_bytes)
        return BattleResponse(**result)
    except RuntimeError as e:
        raise public_error(500, "Battle failed: FFmpeg failed to process the image", e)
    except Exception as e:
        raise public_error(500, "Battle failed", e)