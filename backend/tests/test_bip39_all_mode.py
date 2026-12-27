# BIP-39 "Todos (filtrar tudo)" mode: full-scan job, parts, zip, regression of quantity/upload modes, cancel
import hashlib
import io
import json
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
WORDS = "primary fame economy share crisp orient ride immense dish pact join remember".split()
V1 = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
JOBS_DIR = Path("/tmp/bip39_jobs")


def valid(phrase):
    p = phrase.split()
    if len(p) != 12 or any(w not in IDX for w in p):
        return False
    n = 0
    for w in p:
        n = (n << 11) | IDX[w]
    return hashlib.sha256((n >> 4).to_bytes(16, "big")).digest()[0] >> 4 == (n & 0xF)


def wait(jid, timeout=120):
    t = time.time()
    while time.time() - t < timeout:
        j = requests.get(f"{API}/bip39/jobs/{jid}").json()
        if j["status"] != "running":
            return j
        time.sleep(1)
    raise AssertionError("job timeout")


@pytest.fixture(scope="module")
def full_job():
    """Uses FULL_JOB_ID env (a finished all-mode job, e.g. the one started from the UI)."""
    jid = os.environ.get("FULL_JOB_ID")
    if not jid:
        pytest.skip("FULL_JOB_ID not set")
    j = requests.get(f"{API}/bip39/jobs/{jid}").json()
    assert j["status"] == "done", j
    return j


# full-run job summary
def test_full_job_summary(full_job):
    assert full_job["mode"] == "all"
    assert full_job["scanned"] == 479001600
    assert 29_500_000 < full_job["found"] < 30_400_000
    assert full_job["parts"] == -(-full_job["found"] // 5000)
    assert full_job["parts"] == 5990 or abs(full_job["parts"] - 5990) < 100


def _part(jid, n):
    r = requests.get(f"{API}/bip39/jobs/{jid}/parts/{n}")
    assert r.status_code == 200, r.text[:200]
    return r.text.splitlines()


# part 1, middle part, last part: line counts + checksums
def test_parts_content(full_job):
    jid, parts = full_job["id"], full_job["parts"]
    for n in (1, parts // 2):
        lines = _part(jid, n)
        assert len(lines) == 5000
        assert all(valid(l) for l in lines)
        assert all(sorted(l.split()) == sorted(WORDS) for l in lines[:200])
    last = _part(jid, parts)
    assert 0 < len(last) <= 5000
    assert len(last) == full_job["found"] - (parts - 1) * 5000
    assert all(valid(l) for l in last)
    assert requests.get(f"{API}/bip39/jobs/{jid}/parts/{parts + 1}").status_code == 404


# no duplicates across first 20 parts
def test_no_duplicates_first_20(full_job):
    seen = []
    for n in range(1, 21):
        seen += _part(full_job["id"], n)
    assert len(seen) == 100000 and len(set(seen)) == 100000


# zip range
def test_zip(full_job):
    jid = full_job["id"]
    r = requests.get(f"{API}/bip39/jobs/{jid}/zip?first=1&last=3")
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert len(z.namelist()) == 3
    assert z.read(z.namelist()[0]).decode().splitlines() == _part(jid, 1)
    r = requests.get(f"{API}/bip39/jobs/{jid}/zip?first=1&last=501")
    assert r.status_code == 422
    # for 5k parts the cap is 1M lines => 200 files
    assert requests.get(f"{API}/bip39/jobs/{jid}/zip?first=1&last=201").status_code == 422


# persisted job json survives reload (json file exists on disk)
def test_job_json_persisted(full_job):
    p = JOBS_DIR / f"{full_job['id']}.json"
    assert p.exists()
    assert json.loads(p.read_text())["status"] == "done"


# quantity mode regression
def test_quantity_mode_two_parts():
    t = time.time()
    r = requests.post(f"{API}/bip39/filter-generated", json={"words": WORDS, "part_size": 1000, "parts": 2, "all_parts": False})
    assert r.status_code == 200
    j = wait(r.json()["id"])
    assert j["status"] == "done" and j["parts"] == 2 and j["found"] == 2000
    assert time.time() - t < 60
    for n in (1, 2):
        lines = _part(j["id"], n)
        assert len(lines) == 1000 and all(valid(l) for l in lines)


# upload/paste regression
def test_paste_mode():
    r = requests.post(f"{API}/bip39/filter-upload", data={"part_size": 1000, "text": V1 + "\n" + "abandon " * 12})
    assert r.status_code == 200
    j = r.json()
    assert j["status"] == "done" and j["found"] == 1 and j["parts"] == 1
    assert _part(j["id"], 1) == [V1]


# invalid words
def test_invalid_words():
    w = WORDS[:11] + ["xyzzy"]
    r = requests.post(f"{API}/bip39/filter-generated", json={"words": w, "part_size": 1000, "all_parts": True})
    assert r.status_code == 422 and "xyzzy" in r.json()["detail"]
