import cv2
import numpy as np

from app.services.image_preprocess import preprocess_page_image


def test_opencv_preprocess_detects_skew_and_saves_before_after(tmp_path):
    # Create synthetic invoice-like white page with horizontal text bars tilted by +5 degrees
    img = np.full((900, 700, 3), 245, dtype=np.uint8)
    for y in range(120, 760, 52):
        cv2.rectangle(img, (80, y), (600, y + 14), (30, 30, 30), -1)

    m = cv2.getRotationMatrix2D((350, 450), 5.0, 1.0)
    skewed = cv2.warpAffine(img, m, (700, 900), borderValue=(230, 230, 230))

    orig_out = tmp_path / "orig.png"
    proc_out = tmp_path / "proc.png"
    res = preprocess_page_image(skewed, orig_out, proc_out, run_full_pipeline=True)

    assert orig_out.exists()
    assert proc_out.exists()
    assert res.metadata["deskew_applied"] is True
    assert abs(res.metadata["skew_angle_deg"]) > 2.0
    assert "adaptive_threshold" in res.metadata["steps"]
