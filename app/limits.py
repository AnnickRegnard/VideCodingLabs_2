"""Request and image limits for the API (Exercise 10, group E).

- MAX_UPLOAD_BYTES: largest accepted upload. Enforced twice: by
  BodySizeLimitMiddleware from the Content-Length header (413 before the body
  is parsed) or while the body streams in (chunked uploads), and again on the
  spooled UploadFile before it is read into memory.
- MAX_IMAGE_PIXELS: largest accepted image (width x height). Pillow's own
  limit is lowered to the same value and its DecompressionBombWarning is
  turned into an error, so a tiny file that decodes to a huge image is
  refused before any pixel data is allocated.

images/amazonas.jpg (6.2 MB, 2337x1506 = 3.5 MP), used in the README
examples, is well inside both limits.
"""
import io
import json
import warnings

from fastapi import HTTPException, UploadFile
from PIL import Image

MAX_UPLOAD_BYTES = 20 * 1024 * 1024          # 20 MB per image upload
MULTIPART_OVERHEAD_BYTES = 1024 * 1024       # boundaries, headers, form fields
MAX_REQUEST_BYTES = MAX_UPLOAD_BYTES + MULTIPART_OVERHEAD_BYTES
MAX_IMAGE_PIXELS = 25_000_000                # 25 MP, e.g. 6000x4000 photos
# JSON body limit for /color/* (Ex 10, F): 10,000 pixels written as
# {"r": 255, "g": 255, "b": 255} take ~330 KB, so 512 KB leaves room for
# pretty-printed JSON and still stops multi-MB bodies before parsing.
MAX_JSON_BODY_BYTES = 512 * 1024

# Pillow warns above MAX_IMAGE_PIXELS and only raises above twice that; make
# the warning an error so the limit really is MAX_IMAGE_PIXELS.
# https://pillow.readthedocs.io/en/stable/reference/Image.html#PIL.Image.open
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
warnings.simplefilter("error", Image.DecompressionBombWarning)


def _too_large(detail: str) -> HTTPException:
    return HTTPException(status_code=413, detail=detail)


def open_upload_image(file: UploadFile) -> Image.Image:
    """Open an uploaded image after checking its byte size and pixel count.

    Raises HTTPException 413 for files over MAX_UPLOAD_BYTES and 400 for
    images over MAX_IMAGE_PIXELS. Other decoding errors are left to the
    caller, which turns them into "Invalid image" 400 answers as before.
    """
    # Size of the spooled upload, without reading it into memory
    size = file.size
    if size is None:
        file.file.seek(0, io.SEEK_END)
        size = file.file.tell()
        file.file.seek(0)
    if size > MAX_UPLOAD_BYTES:
        raise _too_large(f"File too large (max {MAX_UPLOAD_BYTES // (1024 * 1024)} MB)")

    contents = file.file.read(MAX_UPLOAD_BYTES + 1)
    try:
        img = Image.open(io.BytesIO(contents))   # reads the header only
    except (Image.DecompressionBombWarning, Image.DecompressionBombError):
        img = None
    if img is None or img.width * img.height > MAX_IMAGE_PIXELS:
        raise HTTPException(
            status_code=400,
            detail=f"Image too large (max {MAX_IMAGE_PIXELS // 1_000_000} megapixels)")
    return img


class BodySizeLimitMiddleware:
    """Pure ASGI middleware that refuses request bodies over a byte limit.

    `limits` maps a path prefix to a byte limit; the longest matching prefix
    wins, `default` applies to every other path. Requests that announce a
    larger Content-Length get 413 at once, without the body being read;
    bodies without Content-Length (chunked) are counted while they stream in.
    """

    def __init__(self, app, default: int, limits: dict = None):
        self.app = app
        self.default = default
        self.limits = sorted((limits or {}).items(), key=lambda kv: -len(kv[0]))

    def _limit_for(self, path: str) -> int:
        for prefix, limit in self.limits:
            if path.startswith(prefix):
                return limit
        return self.default

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = self._limit_for(scope["path"])

        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length")
        if declared is not None:
            try:
                too_big = int(declared) > limit
            except ValueError:
                too_big = False   # let the server/parser reject a bad header
            if too_big:
                await self._reject(send, limit)
                return

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    # FastAPI re-raises HTTPException from body parsing, so
                    # this becomes a normal 413 JSON response
                    raise _too_large(f"Request body too large (max {limit} bytes)")
            return message

        await self.app(scope, limited_receive, send)

    @staticmethod
    async def _reject(send, limit):
        body = json.dumps({"detail": f"Request body too large (max {limit} bytes)"}).encode()
        await send({"type": "http.response.start", "status": 413,
                    "headers": [(b"content-type", b"application/json"),
                                (b"content-length", str(len(body)).encode()),
                                (b"connection", b"close")]})
        await send({"type": "http.response.body", "body": body})
