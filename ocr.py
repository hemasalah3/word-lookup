import io
import os
import re
import shutil

import pytesseract
from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice, QRect

COMMON_TESSERACT_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
]


def _configure_tesseract():
    """Find tesseract.exe on PATH or in standard Windows install folders."""
    found = shutil.which("tesseract")
    if found:
        pytesseract.pytesseract.tesseract_cmd = found
        return

    for path in COMMON_TESSERACT_PATHS:
        if os.path.isfile(path):
            pytesseract.pytesseract.tesseract_cmd = path
            return


def _image_to_pil(qimage):
    """Convert a QImage to a PIL Image in memory."""
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    qimage.save(buffer, "PNG")
    image = Image.open(io.BytesIO(bytes(buffer.data())))
    image.load()
    buffer.close()
    return image


def _run_tesseract_words(image, dpr):
    """Run English Tesseract OCR on a PIL image and return filtered word dicts."""
    try:
        data = pytesseract.image_to_data(
            image,
            lang="eng",
            config="--psm 11",
            output_type=pytesseract.Output.DICT,
        )
    except pytesseract.TesseractNotFoundError as exc:
        raise RuntimeError(
            "Tesseract OCR not found. Install Tesseract for Windows and restart the app."
        ) from exc
    except (pytesseract.TesseractError, OSError) as exc:
        raise RuntimeError(f"OCR failed: {exc}") from exc

    words = []
    for i, raw_text in enumerate(data["text"]):
        text = raw_text.strip()
        if not text:
            continue

        try:
            conf = float(data["conf"][i])
        except ValueError:
            continue

        if conf < 30:
            continue

        if not any(ch.isascii() and ch.isalpha() for ch in text):
            continue

        x = round(data["left"][i] / dpr)
        y = round(data["top"][i] / dpr)
        w = round(data["width"][i] / dpr)
        h = round(data["height"][i] / dpr)
        if w <= 0 or h <= 0:
            continue

        words.append(
            {
                "text": text,
                "rect": QRect(x, y, w, h),
                "conf": conf,
                "block": int(data["block_num"][i]),
                "par": int(data["par_num"][i]),
                "line": int(data["line_num"][i]),
                "order": i,
            }
        )

    return words


def _overlap_ratio(a, b):
    """Return intersection area divided by the smaller box's area."""
    inter = a.intersected(b)
    if inter.isEmpty():
        return 0.0
    inter_area = inter.width() * inter.height()
    min_area = min(a.width() * a.height(), b.width() * b.height())
    return inter_area / min_area if min_area > 0 else 0.0


def _merge_words(primary, secondary):
    """Merge bright-text OCR words into normal OCR words, keeping the best hit."""
    merged = list(primary)
    for cand in secondary:
        best_idx = -1
        best_ov = 0.0
        for idx, existing in enumerate(merged):
            ov = _overlap_ratio(existing["rect"], cand["rect"])
            if ov > best_ov:
                best_ov = ov
                best_idx = idx

        if best_idx == -1 or best_ov < 0.35:
            # New word missed by the normal pass (e.g., white game subtitles).
            cand["block"] = -1
            cand["par"] = -1
            merged.append(cand)
        else:
            existing = merged[best_idx]
            # Replace partial/lower-confidence reads (e.g., 'eauty' -> 'beauty').
            cand_score = (len(_split_punctuation(cand["text"])[1]), cand["conf"])
            exist_score = (len(_split_punctuation(existing["text"])[1]), existing["conf"])
            if cand["conf"] >= 50 and (
                cand["conf"] > existing["conf"] + 10
                or (
                    cand_score[0] > exist_score[0]
                    and cand["conf"] >= existing["conf"] - 5
                )
            ):
                cand["block"] = existing["block"]
                cand["par"] = existing["par"]
                merged[best_idx] = cand

    return merged


def extract_words(qimage):
    """Run two-pass English OCR (normal + bright-text mask for games/dark UI)."""
    _configure_tesseract()
    image = _image_to_pil(qimage)
    dpr = qimage.devicePixelRatio() or 1.0

    normal_words = _run_tesseract_words(image, dpr)
    # Bright-text pass catches white subtitles/HUD text over textured game scenes.
    gray = image.convert("L")
    bright_mask = gray.point(lambda p: 0 if p > 200 else 255)
    bright_words = _run_tesseract_words(bright_mask, dpr)

    return _merge_words(normal_words, bright_words)


def _same_visual_line_words(words, target):
    """Collect words sitting on the same horizontal visual line as target."""
    trect = target["rect"]
    tcenter = trect.center().y()
    max_dy = max(trect.height() * 0.75, 10)
    line_words = [
        w
        for w in words
        if abs(w["rect"].center().y() - tcenter) <= max_dy
    ]
    line_words.sort(key=lambda w: w["rect"].left())
    return line_words


def _split_punctuation(text):
    """Split a token into (leading_punct, core_word, trailing_punct)."""
    match = re.match(r"^([^A-Za-z0-9]*)(.*?)([^A-Za-z0-9]*)$", text)
    if not match:
        return "", text, ""
    return match.group(1), match.group(2), match.group(3)


def get_context_sentence(words, target):
    """Return (before_text, core_word, after_text) around target for context translation."""
    # Group geometrically by visual lines so normal + bright-text OCR passes merge seamlessly.
    target_line = _same_visual_line_words(words, target)
    if target_line:
        line_h = max(target["rect"].height(), 12)
        min_x = min(w["rect"].left() for w in target_line) - line_h * 4
        max_x = max(w["rect"].right() for w in target_line) + line_h * 4
        base_y = target["rect"].center().y()

        nearby = [
            w
            for w in words
            if w["rect"].right() >= min_x
            and w["rect"].left() <= max_x
            and abs(w["rect"].center().y() - base_y) <= line_h * 2.2
            and w["rect"].height() <= line_h * 1.8
        ]
        # Sort into visual lines top-to-bottom, left-to-right.
        nearby.sort(key=lambda w: (w["rect"].center().y(), w["rect"].left()))
        lines = []
        for w in nearby:
            wy = w["rect"].center().y()
            if lines and abs(wy - lines[-1][0]["rect"].center().y()) <= line_h * 0.75:
                lines[-1].append(w)
            else:
                lines.append([w])
        group = []
        for line in lines:
            line.sort(key=lambda w: w["rect"].left())
            group.extend(line)
    else:
        group = [target]

    if target not in group:
        group = [target]

    idx = group.index(target)

    # Expand to the surrounding sentence boundaries (., !, ?).
    start = idx
    while start > 0:
        if group[start - 1]["text"].endswith((".", "!", "?")):
            break
        start -= 1

    end = idx
    while end < len(group) - 1:
        if group[end]["text"].endswith((".", "!", "?")):
            break
        end += 1

    # Keep the sentence compact so translation stays fast and accurate.
    max_before = 12
    max_after = 14
    start = max(start, idx - max_before)
    end = min(end, idx + max_after)

    lead_p, core, trail_p = _split_punctuation(target["text"])
    if not core:
        core = target["text"]
        lead_p = ""
        trail_p = ""

    before_tokens = [w["text"] for w in group[start:idx]]
    after_tokens = [w["text"] for w in group[idx + 1 : end + 1]]

    before_text = " ".join(before_tokens)
    if lead_p:
        before_text = f"{before_text} {lead_p}".strip()

    after_text = " ".join(after_tokens)
    if trail_p:
        after_text = f"{trail_p}{(' ' + after_text) if after_text else ''}"

    return before_text, core, after_text
