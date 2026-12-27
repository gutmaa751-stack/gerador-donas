import math
import hashlib
from collections import Counter
from typing import List
from fastapi import HTTPException


def _clean(words: List[str]) -> List[str]:
    cleaned = [w.strip() for w in words]
    if any(not w or " " in w for w in cleaned):
        raise HTTPException(status_code=422, detail="Informe exatamente 12 palavras, uma por posição.")
    return cleaned


def _total(words: List[str]) -> int:
    total = math.factorial(len(words))
    for c in Counter(words).values():
        total //= math.factorial(c)
    return total


def _unrank(words: List[str], k: int, ways_total: int = 0) -> List[int]:
    order = list(dict.fromkeys(words))
    counts = [words.count(w) for w in order]
    n = len(words)
    ways_total = ways_total or _total(words)
    result = []
    for pos in range(n):
        left = n - pos
        for i, c in enumerate(counts):
            if c == 0:
                continue
            w = ways_total * c // left
            if k < w:
                result.append(i)
                counts[i] -= 1
                ways_total = w
                break
            k -= w
    return result


_M64 = (1 << 64) - 1


def _mix(x: int, key: int) -> int:
    x = ((x ^ key) * 0x9E3779B97F4A7C15) & _M64
    x ^= x >> 29
    x = (x * 0xBF58476D1CE4E5B9) & _M64
    x ^= x >> 32
    return x


def _make_shuffler(words: List[str], total: int):
    if total <= 1:
        return lambda i: i
    digest = hashlib.blake2b("\x1f".join(words).encode("utf-8"), digest_size=48).digest()
    keys = [int.from_bytes(digest[j * 8:(j + 1) * 8], "big") for j in range(6)]
    bits = max(2, (total - 1).bit_length())
    bits += bits % 2
    half = bits // 2
    mask = (1 << half) - 1

    def permute(i: int) -> int:
        while True:
            left, right = i >> half, i & mask
            for key in keys:
                left, right = right, left ^ (_mix(right, key) & mask)
            i = (left << half) | right
            if i < total:
                return i

    return permute


def _next_perm(a: List[int]) -> bool:
    i = len(a) - 2
    while i >= 0 and a[i] >= a[i + 1]:
        i -= 1
    if i < 0:
        return False
    j = len(a) - 1
    while a[j] <= a[i]:
        j -= 1
    a[i], a[j] = a[j], a[i]
    a[i + 1:] = reversed(a[i + 1:])
    return True
