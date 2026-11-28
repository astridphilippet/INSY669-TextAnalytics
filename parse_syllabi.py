import csv
import re
from collections import Counter
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data/raw"
MAP = ROOT / "file_map.csv"
OUT = ROOT / "data/processed/blocks.csv"
EXCLUDED_OUT = ROOT / "data/processed/excluded.txt"
MIN_CHARS = 100

PCT_RE = re.compile(r"\d\s*%")
DATE_RE = re.compile(
    r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}\b"
    r"|\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}(/\d{2,4})?\b",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"\(?\b\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b")


def inside(obj, bbox):
    x0, top, x1, bottom = bbox
    return obj["x0"] >= x0 and obj["top"] >= top and obj["x1"] <= x1 and obj["bottom"] <= bottom


def page_blocks(page):
    out = []
    tables = page.find_tables()
    for t in tables:
        for row in t.extract():
            cells = [c.strip() for c in row if c and c.strip()]
            if cells:
                out.append((" | ".join(cells), True))
    bboxes = [t.bbox for t in tables]
    prose = page.filter(lambda o: not any(inside(o, b) for b in bboxes)) if bboxes else page
    for line in (prose.extract_text() or "").split("\n"):
        if line.strip():
            out.append((line.strip(), False))
    return out


def looks_heading(text):
    return len(text.split()) <= 8 and not text.endswith((".", ",", ";", ":"))


def load_map():
    with MAP.open(encoding="utf-8") as f:
        return {r["filename"]: r for r in csv.DictReader(f) if r["include"].strip().lower() == "yes"}


def main():
    mapping = load_map()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows, excluded = [], []

    for pdf_path in sorted(RAW.rglob("*.pdf")):
        info = mapping.get(pdf_path.name)
        if info is None:
            excluded.append(f"NOT IN file_map.csv (or include=no): {pdf_path}")
            continue
        sid = info["syllabus_id"]

        with pdfplumber.open(pdf_path) as pdf:
            n_pages = len(pdf.pages)
            blocks = []
            for pno, page in enumerate(pdf.pages, 1):
                for text, in_t in page_blocks(page):
                    blocks.append((text, pno, in_t))

        if sum(len(t) for t, _, _ in blocks) < MIN_CHARS:
            excluded.append(f"SCANNED/EMPTY: {pdf_path}")
            continue

        pages_seen = {}
        for text, pno, in_t in blocks:
            if not in_t:
                pages_seen.setdefault(text, set()).add(pno)
        repeated = {t for t, pg in pages_seen.items() if n_pages >= 4 and len(pg) > n_pages / 2}

        seen, k = set(), 0
        for text, pno, in_t in blocks:
            if text in repeated or text in seen:
                continue
            seen.add(text)
            k += 1
            clean = PHONE_RE.sub("[PHONE]", EMAIL_RE.sub("[EMAIL]", text))
            rows.append({
                "syllabus_id": sid,
                "university": info["university"],
                "course": info["course"],
                "block_id": f"{sid}_{k:04d}",
                "page": pno,
                "text": clean,
                "in_table": in_t,
                "has_pct": bool(PCT_RE.search(text)),
                "has_date": bool(DATE_RE.search(text)),
                "has_email": bool(EMAIL_RE.search(text)),
                "looks_heading": looks_heading(text),
            })

    fields = ["syllabus_id", "university", "course", "block_id", "page", "text", "in_table",
              "has_pct", "has_date", "has_email", "looks_heading"]
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    EXCLUDED_OUT.write_text("\n".join(excluded), encoding="utf-8")

    print(f"Wrote {len(rows)} blocks from {len({r['syllabus_id'] for r in rows})} syllabi")
    print(f"Excluded {len(excluded)} files (see {EXCLUDED_OUT})")


if __name__ == "__main__":
    main()