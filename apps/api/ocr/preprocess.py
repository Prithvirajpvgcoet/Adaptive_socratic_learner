"""OpenCV handwriting image cleanup: grayscale, denoise, adaptive threshold, deskew, crop."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np


def _deskew_binary(gray: np.ndarray, binary_inv: np.ndarray) -> tuple[np.ndarray, float]:
    coords = np.column_stack(np.where(binary_inv > 0))
    if len(coords) < 20:
        return gray, 0.0
    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle
    if abs(angle) < 0.5 or abs(angle) > 15.0:
        return gray, 0.0

    h, w = gray.shape[:2]
    center = (w // 2, h // 2)
    mat = cv2.getRotationMatrix2D(center, angle, 1.0)
    rotated = cv2.warpAffine(gray, mat, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return rotated, round(float(angle), 2)


def preprocess_handwriting_image(image_bytes: bytes) -> tuple[bytes, dict[str, Any]]:
    """Clean a photographed handwritten answer sheet and return PNG bytes + metrics."""
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Uploaded file could not be decoded as a valid image.")

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    denoised = cv2.GaussianBlur(gray, (3, 3), 0)

    # Binary inverse mask for deskew & tight foreground crop
    thresh_inv = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 25, 11
    )
    deskewed, angle = _deskew_binary(denoised, thresh_inv)

    cleaned = cv2.adaptiveThreshold(
        deskewed, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 25, 11
    )

    # Tight crop around ink pixels with 16px margin
    ink_coords = np.column_stack(np.where(cleaned < 128))
    if len(ink_coords) > 20:
        y0, x0 = ink_coords.min(axis=0)
        y1, x1 = ink_coords.max(axis=0)
        h, w = cleaned.shape[:2]
        pad = 16
        cleaned = cleaned[max(0, y0 - pad) : min(h, y1 + pad), max(0, x0 - pad) : min(w, x1 + pad)]

    ok, encoded = cv2.imencode(".png", cleaned)
    if not ok:
        raise ValueError("Failed to encode preprocessed PNG image.")

    h_out, w_out = cleaned.shape[:2]
    return encoded.tobytes(), {"width": int(w_out), "height": int(h_out), "deskew_deg": angle}
