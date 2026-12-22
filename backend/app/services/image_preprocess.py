import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np


@dataclass
class PreprocessResult:
    processed_image: np.ndarray
    original_path: Path
    processed_path: Path
    metadata: dict[str, Any] = field(default_factory=dict)


def estimate_skew_angle(binary_inv: np.ndarray) -> float:
    """
    Estimate document skew angle in degrees using minAreaRect on text pixels
    plus projection-variance refinement. Bounded to [-15.0, +15.0].
    """
    # Use small morphological dilation so characters merge into text lines
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 3))
    dilated = cv2.dilate(binary_inv, kernel, iterations=1)
    coords = np.column_stack(np.where(dilated > 0))
    if coords.shape[0] < 200:
        return 0.0

    # Sample if huge image to keep fast
    if coords.shape[0] > 40000:
        step = coords.shape[0] // 40000
        coords = coords[::step]

    # Try contour-based line orientations first (more robust than whole-page bbox)
    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    angles: list[float] = []
    weights: list[float] = []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < 400:
            continue
        rect = cv2.minAreaRect(cnt)
        (w, h) = rect[1]
        if w < 10 or h < 4:
            continue
        aspect = max(w, h) / max(1.0, min(w, h))
        if aspect < 2.2:
            continue
        angle = rect[2]
        if w < h:
            angle = angle - 90.0
        if angle < -45.0:
            angle += 90.0
        elif angle > 45.0:
            angle -= 90.0
        if -15.0 <= angle <= 15.0:
            angles.append(angle)
            weights.append(area)

    if angles:
        # Weighted median approximation for robustness against outliers
        sorted_pairs = sorted(zip(angles, weights), key=lambda p: p[0])
        total_w = sum(weights)
        acc = 0.0
        for ang, wt in sorted_pairs:
            acc += wt
            if acc >= total_w * 0.5:
                return round(float(ang), 2)

    # Fallback: projection score sweep from -10° to +10° in 0.5° steps
    h, w = binary_inv.shape[:2]
    scale = min(1.0, 900.0 / max(h, w))
    small = cv2.resize(binary_inv, (0, 0), fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    sh, sw = small.shape[:2]
    center = (sw / 2.0, sh / 2.0)

    best_angle = 0.0
    best_score = -1.0
    for test_angle in np.arange(-10.0, 10.5, 0.5):
        m = cv2.getRotationMatrix2D(center, float(test_angle), 1.0)
        rot = cv2.warpAffine(small, m, (sw, sh), flags=cv2.INTER_NEAREST, borderValue=0)
        hist = np.sum(rot > 0, axis=1).astype(np.float64)
        score = float(np.sum((hist[1:] - hist[:-1]) ** 2))
        if score > best_score:
            best_score = score
            best_angle = float(test_angle)
    return round(best_angle, 2)


def rotate_image(image: np.ndarray, angle_deg: float, border_value: int | tuple[int, int, int] = 255) -> np.ndarray:
    if abs(angle_deg) < 0.3:
        return image
    h, w = image.shape[:2]
    center = (w / 2.0, h / 2.0)
    m = cv2.getRotationMatrix2D(center, angle_deg, 1.0)
    return cv2.warpAffine(
        image,
        m,
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=border_value,
    )


def preprocess_page_image(
    bgr_image: np.ndarray,
    original_out: Path,
    processed_out: Path,
    run_full_pipeline: bool = True,
) -> PreprocessResult:
    """
    Runs the full OpenCV document preprocessing pipeline:
      1. Save original page preview
      2. Grayscale conversion
      3. Denoising (bilateral filter / fastNlMeans)
      4. CLAHE contrast enhancement
      5. Skew detection & deskew rotation
      6. Adaptive Gaussian thresholding & unsharp sharpening
      7. Save enhanced preview for Before/After comparison UI
    """
    t0 = time.perf_counter()
    original_out.parent.mkdir(parents=True, exist_ok=True)
    processed_out.parent.mkdir(parents=True, exist_ok=True)

    # Save original preview
    cv2.imwrite(str(original_out), bgr_image)

    h, w = bgr_image.shape[:2]
    gray = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2GRAY) if bgr_image.ndim == 3 else bgr_image.copy()
    orig_contrast = float(np.std(gray))

    steps: list[str] = ["grayscale"]

    if not run_full_pipeline:
        # Digital PDF page: save crisp lightly enhanced preview without binarizing
        cv2.imwrite(str(processed_out), bgr_image)
        return PreprocessResult(
            processed_image=gray,
            original_path=original_out,
            processed_path=processed_out,
            metadata={
                "width": w,
                "height": h,
                "skew_angle_deg": 0.0,
                "deskew_applied": False,
                "contrast_before": round(orig_contrast, 2),
                "contrast_after": round(orig_contrast, 2),
                "steps": ["digital_render"],
                "preprocess_time_ms": round((time.perf_counter() - t0) * 1000, 1),
            },
        )

    # Upscale very small images so Tesseract reads fonts accurately
    if max(h, w) < 1200:
        scale = min(2.0, 1400.0 / max(1, max(h, w)))
        gray = cv2.resize(gray, (0, 0), fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        steps.append(f"upscale_{scale:.2f}x")

    # Denoising
    if gray.shape[0] * gray.shape[1] <= 3_500_000:
        denoised = cv2.fastNlMeansDenoising(gray, None, h=10, templateWindowSize=7, searchWindowSize=21)
        steps.append("nl_means_denoise")
    else:
        denoised = cv2.bilateralFilter(gray, d=7, sigmaColor=50, sigmaSpace=50)
        steps.append("bilateral_denoise")

    # Contrast boost via CLAHE
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    enhanced = clahe.apply(denoised)
    steps.append("clahe_contrast")

    # Preliminary Otsu binary (inverted) for skew detection
    _, otsu_inv = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    skew_angle = estimate_skew_angle(otsu_inv)

    deskew_applied = abs(skew_angle) >= 0.35
    if deskew_applied:
        # Rotate clockwise if text tilts counter-clockwise
        enhanced = rotate_image(enhanced, skew_angle, border_value=255)
        steps.append(f"deskew_{skew_angle:+.2f}deg")

    # Background illumination normalization (flattens phone-camera shadows evenly)
    bg_sigma = max(21, int(min(enhanced.shape[:2]) * 0.035) | 1)
    bg = cv2.GaussianBlur(enhanced, (bg_sigma, bg_sigma), 0)
    normalized = cv2.divide(enhanced, bg, scale=255)
    steps.append("bg_normalize")

    # Gentle sharpening (unsharp mask) without ringing halos
    blur = cv2.GaussianBlur(normalized, (0, 0), 1.0)
    sharpened = cv2.addWeighted(normalized, 1.25, blur, -0.25, 0)
    steps.append("unsharp_mask")

    # Crisp Otsu binarization preserves thin character strokes for Tesseract 5 LSTM
    _, cleaned = cv2.threshold(sharpened, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    steps.append("otsu_threshold")

    after_contrast = float(np.std(sharpened))
    cv2.imwrite(str(processed_out), cleaned)

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    return PreprocessResult(
        processed_image=cleaned,
        original_path=original_out,
        processed_path=processed_out,
        metadata={
            "width": w,
            "height": h,
            "skew_angle_deg": skew_angle,
            "deskew_applied": deskew_applied,
            "contrast_before": round(orig_contrast, 2),
            "contrast_after": round(after_contrast, 2),
            "steps": steps,
            "preprocess_time_ms": elapsed_ms,
        },
    )
