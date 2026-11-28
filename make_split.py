import csv
import random
from collections import Counter

SEED = 42
QUOTA = {"McGill": 4, "Bishops": 3, "Maastricht": 3, "UofT": 2, "Queens": 1, "UBC": 1}
FORCED_TEST = ["K24", "A7"]
FORCED_TRAIN = ["A5", "B3", "D15", "K1", "K32"]

syl = {}
with open("file_map.csv", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        if r["include"].strip().lower() == "yes":
            syl[r["syllabus_id"]] = r["university"]

assert sum(QUOTA.values()) == 14, "quotas must add up to 14"
assert set(QUOTA) == set(syl.values()), "quota schools must match file_map schools"
for code in FORCED_TEST + FORCED_TRAIN:
    assert code in syl, f"{code} is not in file_map.csv"

ids = sorted(syl)
rng = random.Random(SEED)
test = set(FORCED_TEST)
for school in sorted(QUOTA):
    forced = [c for c in FORCED_TEST if syl[c] == school]
    need = QUOTA[school] - len(forced)
    pool = [i for i in ids if syl[i] == school and i not in test and i not in FORCED_TRAIN]
    assert need >= 0 and len(pool) >= need, f"not enough syllabi for {school}"
    test.update(rng.sample(pool, need))

with open("split.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["syllabus_id", "university", "split"])
    for i in ids:
        w.writerow([i, syl[i], "test" if i in test else "train"])

print("Test syllabi:", sorted(test))
print("Test by university:", dict(Counter(syl[i] for i in test)))
print("Train:", len(ids) - len(test), "Test:", len(test))
