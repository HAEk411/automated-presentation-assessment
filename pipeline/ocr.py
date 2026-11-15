"""Optional OCR for slides that contain no selectable text (for example PDFs made of images).

Uses RapidOCR (ONNX models bundled in the package, CPU only, works offline).
Install with:  uv add rapidocr onnxruntime
"""
from dataclasses import dataclass
from pathlib import Path
from statistics import median

INSTALL_HINT = "uv add rapidocr onnxruntime"


@dataclass
class OcrReading:
    text: str
    text_area_ratio: float  # share of the image covered by recognized text boxes


def ocr_available() -> bool:
    try:
        import onnxruntime  # noqa: F401
        import rapidocr  # noqa: F401
    except ImportError:
        return False
    return True


class SlideOCR:
    def __init__(self):
        from rapidocr import RapidOCR
        self._engine = RapidOCR(params={"Global.log_level": "critical"})  # it logs every model load

    def read(self, image_path: Path | str) -> OcrReading:
        result = self._engine(str(image_path))
        if result.txts is None or len(result.txts) == 0:
            return OcrReading("", 0.0)

        boxes = []  # (top, left, height, text, area)
        for text, quad in zip(result.txts, result.boxes):
            xs, ys = [p[0] for p in quad], [p[1] for p in quad]
            height = max(ys) - min(ys)
            boxes.append((min(ys), min(xs), height, text, (max(xs) - min(xs)) * height))

        # Reading order: group boxes into lines by vertical position, then left to right.
        tolerance = 0.6 * median(b[2] for b in boxes)
        lines: list[list[tuple]] = []
        for box in sorted(boxes):
            if lines and abs(box[0] - lines[-1][0][0]) <= tolerance:
                lines[-1].append(box)
            else:
                lines.append([box])
        text = "\n".join(" ".join(b[3] for b in sorted(line, key=lambda b: b[1])) for line in lines)

        image_h, image_w = result.img.shape[:2]
        return OcrReading(text, round(min(1.0, sum(b[4] for b in boxes) / (image_w * image_h)), 2))
