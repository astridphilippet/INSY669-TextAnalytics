import csv
import re
from collections import Counter
from pathlib import Path

RAW = Path("data/raw")
OUT = Path("file_map.csv")
CODE_RE = re.compile(r"^\s*([A-Z]+\d+)")

rows, unmatched = [], []
for pdf in sorted(RAW.rglob("*.pdf")):
    m = CODE_RE.match(pdf.stem)
    if not m:
        unmatched.append(str(pdf))
        continue
    parts = [p.strip() for p in re.split(r"\s+-\s+|-", pdf.stem) if p.strip()]
    rows.append({
        "filename": pdf.name,
        "syllabus_id": m.group(1),
        "university": pdf.parent.name,
        "course": parts[-1],
        "include": "yes",
    })

with OUT.open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["filename", "syllabus_id", "university", "course", "include"])
    w.writeheader()
    w.writerows(rows)

counts = Counter(r["syllabus_id"] for r in rows)
repeated = {c: n for c, n in counts.items() if n > 1}
print(f"Wrote {len(rows)} rows to {OUT}")
print(f"Codes used more than once: {repeated if repeated else 'none'}")
print(f"Filenames without a code: {len(unmatched)}")
for u in unmatched:
    print("  ", u)
