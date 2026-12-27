# Verifies UI-downloaded BIP-39 files (checksum, count, duplicates, overlap)
import hashlib, zipfile
from pathlib import Path
WL = Path("/app/backend/bip39_english.txt").read_text().split()
IDX = {w: i for i, w in enumerate(WL)}

def valid(p):
    p = p.split()
    if len(p) != 12 or any(w not in IDX for w in p):
        return False
    n = 0
    for w in p:
        n = (n << 11) | IDX[w]
    return hashlib.sha256((n >> 4).to_bytes(16, "big")).digest()[0] >> 4 == (n & 0xF)

p1 = Path("/tmp/ui_part1.txt").read_text().splitlines()
z = zipfile.ZipFile("/tmp/ui.zip")
zl = {n: z.read(n).decode().splitlines() for n in z.namelist()}
r2 = Path("/tmp/ui_run2.txt").read_text().splitlines()
allz = sum(zl.values(), [])
print("part1", len(p1), all(map(valid, p1)))
print("zip", {k: len(v) for k, v in zl.items()}, all(map(valid, allz)), "dups", len(allz) - len(set(allz)))
print("zip part1 == part1", zl[sorted(zl)[0]] == p1)
print("run2", len(r2), all(map(valid, r2)), "overlap with run1", len(set(r2) & set(allz)))
