import base64
import os
from io import BytesIO

import httpx
from fastapi import FastAPI, HTTPException, Response, UploadFile
from PIL import Image, UnidentifiedImageError

app = FastAPI(title="VESTIA - Virtual try-on")
MAX_BYTES = 5 * 1024 * 1024


async def image_part(upload: UploadFile) -> dict:
    data = await upload.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Each image must be at most 5 MB.")
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as image:
            mime = Image.MIME[image.format]
            image.verify()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(422, "Please upload a valid JPEG, PNG or WebP image.")
    return {"inlineData": {"mimeType": mime, "data": base64.b64encode(data).decode("ascii")}}


@app.get("/health")
def health():
    return {"status": "ok", "service": "ai-tryon-service"}


@app.post("/api/v1/tryon", response_class=Response)
async def try_on(photo: UploadFile, garment: UploadFile):
    parts = [
        {"text": "Completely replace the dress or garment being tried on in the first photo "
                 "with the garment from the second photo. No part of the original dress should "
                 "remain visible, including straps, sleeves, neckline, hem, fabric or pattern. "
                 "Where the new cut leaves an area uncovered, show the person's skin or the "
                 "background as appropriate. Match the new garment's cut, length, color and details. "
                 "Preserve the person's face, body proportions, pose and the surrounding scene."},
        await image_part(photo),
        await image_part(garment),
    ]
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise HTTPException(503, "Virtual try-on is awaiting API configuration.")
    model = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(url, headers={"x-goog-api-key": key}, json={
                "contents": [{"parts": parts}],
                "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
            })
        if response.status_code == 429:
            raise HTTPException(429, "Image generation is unavailable because the Gemini quota was reached.")
        response.raise_for_status()
        for candidate in response.json().get("candidates", []):
            for part in candidate.get("content", {}).get("parts", []):
                image = part.get("inlineData", {})
                if image.get("mimeType") in {"image/png", "image/jpeg", "image/webp"} and image.get("data"):
                    return Response(base64.b64decode(image["data"], validate=True),
                                    media_type=image["mimeType"], headers={"Cache-Control": "no-store"})
    except httpx.TimeoutException:
        raise HTTPException(504, "Image generation timed out.")
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "The image provider could not complete this request.")
    raise HTTPException(422, "No image was generated. Try a different photo or garment.")
