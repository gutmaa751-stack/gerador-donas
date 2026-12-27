# BIP-39 filter + combos regression tests
import hashlib
import io
import os
import time
import zipfile
from pathlib import Path

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
WL = (Path(__file__).parent.parent / "bip39_english.txt").read_text().split()
IDX = {w: i for i, w in enumerate(WL)}
WORDS = "legal winner thank year wave sausage worth useful abandon about zoo yellow".split()
PT = "estou querendo salvar tudo nesse mundo perdido contudo vivemos perdido diretamente feliz".split()
V1 = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
V2 = "legal winner thank year wave sausage worth useful legal winner thank yellow"


def valid(phrase):
    p = phrase.split()
    if len(p) != 12 or any(w not in IDX for w in p):
        return False
    n = 0
    for w in p:
        n = (n << 11) | IDX[w]
    return hashlib.sha256((n >> 4).to_bytes(16, "big")).digest()[0] >> 4 == (n & 0xF)


def wait(jid, timeout=280):
    t = time.time()
    while time.time() - t < timeout:
        j = requests.get(f"{API}/bip39/jobs/{jid}").json()
        if j["status"] != "running":
            return j
        time.sleep(1)
    raise AssertionError("job timeout")


def test_self_checksum_reference():
    assert valid(V1) and valid(V2)
    assert not valid("abandon " * 11 + "abandon")


# combos endpoints still work
def test_combos_info_and_block():
    r = requests.post(f"{API}/combos/info", json={"words": WORDS})
    assert r.status_code == 200 and r.json()["total"] == str(479001600)
    r = requests.post(f"{API}/combos/block", json={"words": WORDS, "block": 1, "block_size": 1000})
    assert r.status_code == 200 and len(r.json()["phrases"]) == 1000
    r = requests.post(f"{API}/combos/download", json={"words": WORDS, "block": 2, "block_size": 1000, "shuffle": False})
    assert r.status_code == 200 and len(r.text.splitlines()) == 1000


STATE = {}


# generated filter 1k x 2
def test_filter_generated_1k_x2():
    r = requests.post(f"{API}/bip39/filter-generated", json={"words": WORDS, "shuffle": True, "part_size": 1000, "parts": 2, "start_index": 1})
    assert r.status_code == 200, r.text
    j = wait(r.json()["id"])
    assert j["status"] == "done" and j["parts"] == 2 and j["found"] == 2000
    allp = []
    for p in (1, 2):
        t = requests.get(f"{API}/bip39/jobs/{j['id']}/parts/{p}")
        assert t.status_code == 200
        lines = t.text.splitlines()
        assert len(lines) == 1000
        assert all(valid(l) for l in lines)
        allp += lines
    assert len(set(allp)) == 2000
    z = requests.get(f"{API}/bip39/jobs/{j['id']}/zip")
    assert z.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(z.content))
    assert len(zf.namelist()) == 2
    zl = sum((zf.read(n).decode().splitlines() for n in zf.namelist()), [])
    assert zl == allp
    assert j["next_index"] > 1 and j["next_index"] - 1 == j["scanned"] or j["next_index"] <= j["scanned"] + 1
    STATE["first"] = set(allp)
    STATE["next"] = j["next_index"]
    assert requests.get(f"{API}/bip39/jobs/{j['id']}/parts/3").status_code == 404


def test_filter_generated_continue_distinct():
    assert "next" in STATE
    r = requests.post(f"{API}/bip39/filter-generated", json={"words": WORDS, "shuffle": True, "part_size": 1000, "parts": 1, "start_index": STATE["next"]})
    j = wait(r.json()["id"])
    lines = requests.get(f"{API}/bip39/jobs/{j['id']}/parts/1").text.splitlines()
    assert len(lines) == 1000 and all(valid(l) for l in lines)
    assert not (set(lines) & STATE["first"])


def test_filter_generated_sequential():
    r = requests.post(f"{API}/bip39/filter-generated", json={"words": WORDS, "shuffle": False, "part_size": 1000, "parts": 1, "start_index": 1})
    j = wait(r.json()["id"])
    lines = requests.get(f"{API}/bip39/jobs/{j['id']}/parts/1").text.splitlines()
    assert len(lines) == 1000 and len(set(lines)) == 1000 and all(valid(l) for l in lines)


def test_filter_generated_invalid_words():
    r = requests.post(f"{API}/bip39/filter-generated", json={"words": PT, "part_size": 1000, "parts": 1})
    assert r.status_code == 422
    assert "BIP-39" in r.json()["detail"]


def test_filter_generated_bad_inputs():
    assert requests.post(f"{API}/bip39/filter-generated", json={"words": WORDS, "part_size": 1234}).status_code == 422
    assert requests.post(f"{API}/bip39/filter-generated", json={"words": WORDS, "parts": 11}).status_code == 422
    assert requests.post(f"{API}/bip39/filter-generated", json={"words": WORDS[:11]}).status_code == 422
    assert requests.post(f"{API}/bip39/filter-generated", json={"words": WORDS, "start_index": 10**12}).status_code == 422


def test_filter_upload_text():
    text = f"{V1}\n{V2}\nabandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon\nfoo bar baz\n{V1}\n"
    r = requests.post(f"{API}/bip39/filter-upload", data={"part_size": "1000", "text": text})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["status"] == "done" and j["found"] == 2 and j["parts"] == 1
    t = requests.get(f"{API}/bip39/jobs/{j['id']}/parts/1").text.splitlines()
    assert t == [V1, V2]


def test_filter_upload_file():
    r = requests.post(f"{API}/bip39/filter-upload", data={"part_size": "1000"}, files={"file": ("a.txt", f"{V2.upper()}\nzzz\n".encode())})
    assert r.status_code == 200 and r.json()["found"] == 1


def test_filter_upload_errors():
    assert requests.post(f"{API}/bip39/filter-upload", data={"part_size": "1000", "text": "  "}).status_code == 422
    assert requests.post(f"{API}/bip39/filter-upload", data={"part_size": "7", "text": V1}).status_code == 422


def test_job_404():
    assert requests.get(f"{API}/bip39/jobs/nope").status_code == 404
    assert requests.get(f"{API}/bip39/jobs/nope/zip").status_code == 404


def test_filter_generated_100k_timing():
    t0 = time.time()
    r = requests.post(f"{API}/bip39/filter-generated", json={"words": WORDS, "shuffle": True, "part_size": 100000, "parts": 1, "start_index": 1})
    j = wait(r.json()["id"], 290)
    el = time.time() - t0
    print(f"100k run took {el:.1f}s scanned={j['scanned']}")
    assert j["status"] == "done" and j["found"] == 100000
    lines = requests.get(f"{API}/bip39/jobs/{j['id']}/parts/1").text.splitlines()
    assert len(lines) == 100000 and len(set(lines)) == 100000
    assert all(valid(l) for l in lines)
