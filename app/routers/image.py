"""Image processing endpoints.

Provides image resize and chroma subsampling using services.
Uses FFmpeg HTTP service when FFMPEG_SERVICE_URL is configured,
falls back to local Pillow/ColorTranslator processing.
"""
import io
from fastapi import APIRouter, UploadFile, File, Query, HTTPException
from fastapi.responses import Response
from PIL import Image
import numpy as np

from app.limits import image_job, open_upload_image
from app.schemas import ResizeRequest, ChromaRequest
from services.color import ColorTranslator
from services.ffmpeg_client import get_ffmpeg_client

router = APIRouter(prefix="/image", tags=["image"])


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
        raise HTTPException(status_code=400, detail=f"Invalid image: {str(e)}")


def _image_to_response(img_array: np.ndarray, format: str = "PNG") -> Response:
    """Convert numpy array to FastAPI Response with image."""
    img = Image.fromarray(img_array.astype(np.uint8))
    buf = io.BytesIO()
    img.save(buf, format=format)
    buf.seek(0)
    media_type = "image/png" if format == "PNG" else "image/jpeg"
    return Response(content=buf.getvalue(), media_type=media_type)


# Plain `def` (not `async def`): FastAPI runs it in the threadpool, so the
# CPU work does not block the event loop (Ex 10, G)
@router.post("/resize")
@image_job
def resize_image(
    file: UploadFile = File(..., description="Image file to resize"),
    scale: int = Query(default=2, ge=1, description="Downscale factor (>=1)")
):
    """Downscale an uploaded image by the given factor.

    Uses FFmpeg service when available (via FFMPEG_SERVICE_URL),
    falls back to Pillow's high-quality LANCZOS resampling.

    Args:
        file: Uploaded image file.
        scale: Downscale factor (default 2).

    Returns:
        Resized image as PNG.
    """
    # Load image
    img_array = _load_image(file)
    h, w = img_array.shape[:2]

    # Calculate new dimensions
    new_h, new_w = h // scale, w // scale
    if new_h == 0 or new_w == 0:
        raise HTTPException(status_code=400, detail="Scale too large for image dimensions")

    # Use FFmpeg client (handles remote/local automatically)
    ffmpeg_client = get_ffmpeg_client()
    try:
        resized_array = ffmpeg_client.resize(img_array, scale)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Resize failed: {str(e)}")

    return _image_to_response(resized_array)


# Plain `def` (not `async def`): FastAPI runs it in the threadpool, so the
# CPU work does not block the event loop (Ex 10, G)
@router.post("/chroma")
@image_job
def chroma_subsampling(
    file: UploadFile = File(..., description="Image file"),
    subsampling: str = Query(default="4:2:0", pattern=r"^(4:4:4|4:2:2|4:2:0)$",
                              description="Chroma subsampling mode")
):
    """Apply chroma subsampling to an image.

    Uses FFmpeg service when available (via FFMPEG_SERVICE_URL),
    falls back to local ColorTranslator processing.

    Converts RGB->YUV, subsamples U/V channels, upsamples back,
    converts YUV->RGB, returns result.

    Args:
        file: Uploaded image file.
        subsampling: Chroma subsampling mode (4:4:4, 4:2:2, 4:2:0).

    Returns:
        Processed image as PNG.
    """
    # Load image
    img_array = _load_image(file)

    # Use FFmpeg client (handles remote/local automatically)
    ffmpeg_client = get_ffmpeg_client()
    try:
        processed_array = ffmpeg_client.chroma_subsampling(img_array, subsampling)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Chroma subsampling failed: {str(e)}")

    return _image_to_response(processed_array)