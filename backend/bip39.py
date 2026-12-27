import asyncio
import hashlib
import io
import os
import time
import uuid
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import List, Literal, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from combos import _clean, _make_shuffler, _next_perm, _total, _unrank

WORDLIST = (Path(__file__).parent / "bip39_english.txt").read_text().split()
WORD_INDEX = {w: i for i, w in enumerate(WORDLIST)}
JOBS_DIR = Path("/tmp/bip39_jobs")
JOBS_DIR.mkdir(parents=True, exist_ok=True)
JOBS: dict = {}
CHUNK = 10000
WORKERS = max(1, min(16, os.cpu_count() or 1))
_pool: Optional[ProcessPoolExecutor] = None

router = APIRouter(prefix="/bip39")


def _pool_get() -> ProcessPoolExecutor:
    global _pool
    if _pool is None:
        _pool = ProcessPoolExecutor(max_workers=WORKERS)
    return _pool


def checksum_ok(idx: List[int]) -> bool:
    n = 0
    for i in idx:
        n = (n << 11) | i
    entropy = (n >> 4).to_bytes(16, "big")
    return hashlib.sha256(entropy).digest()[0] >> 4 == (n & 0xF)


def phrase_valid(phrase: str) -> bool:
    parts = phrase.lower().split()
    if len(parts) != 12:
        return False
    idx = [WORD_INDEX.get(w) for w in parts]
    if None in idx:
        return False
    return checksum_ok(idx)


def scan_chunk(words: List[str], shuffle: bool, start: int, count: int):
    """Scan indices [start, start+count) and return (index, phrase) pairs with a valid BIP-39 checksum."""
    order = list(dict.fromkeys(words))
    bip = [WORD_INDEX[w] for w in order]
    total = _total(words)
    count = min(count, total - start)
    out = []
    if count <= 0:
        return out
    if shuffle:
        permute = _make_shuffler(words, total)
        for j in range(count):
            perm = _unrank(words, permute(start + j), total)
            if checksum_ok([bip[i] for i in perm]):
                out.append((start + j, " ".join(order[i] for i in perm)))
    else:
        perm = _unrank(words, start, total)
        for j in range(count):
            if checksum_ok([bip[i] for i in perm]):
                out.append((start + j, " ".join(order[i] for i in perm)))
            if not _next_perm(perm):
                break
    return out


def _cleanup():
    now = time.time()
    for jid in [k for k, v in JOBS.items() if now - v["created"] > 3600]:
        JOBS.pop(jid, None)
        (JOBS_DIR / f"{jid}.txt").unlink(missing_ok=True)


def _new_job(kind: str, part_size: int, target: int) -> dict:
    _cleanup()
    jid = uuid.uuid4().hex[:12]
    job = {
        "id": jid, "kind": kind, "status": "running", "part_size": part_size, "target": target,
        "found": 0, "scanned": 0, "next_index": 0, "start_index": 0, "total": 0,
        "parts": 0, "error": "", "created": time.time(), "cancel": False,
    }
    JOBS[jid] = job
    return job


def _finish(job: dict, lines: List[str]):
    (JOBS_DIR / f"{job['id']}.txt").write_text("\n".join(lines) + ("\n" if lines else ""))
    job["found"] = len(lines)
    job["parts"] = -(-len(lines) // job["part_size"]) if lines else 0
    job["status"] = "done"


class GenFilterInput(BaseModel):
    words: List[str] = Field(min_length=12, max_length=12)
    shuffle: bool = True
    part_size: Literal[1000, 5000, 10000, 20000, 30000, 50000, 100000] = 1000
    parts: int = Field(default=1, ge=1, le=10)
    start_index: int = Field(default=1, ge=1)


async def _run_generated(job: dict, words: List[str], shuffle: bool, start: int):
    loop = asyncio.get_running_loop()
    total = job["total"]
    pos = start
    lines: List[str] = []
    last_idx = start - 1
    try:
        while pos < total and len(lines) < job["target"] and not job["cancel"]:
            futs = []
            for w in range(WORKERS):
                s = pos + w * CHUNK
                if s >= total:
                    break
                futs.append(loop.run_in_executor(_pool_get(), scan_chunk, words, shuffle, s, CHUNK))
            results = await asyncio.gather(*futs)
            pos = min(total, pos + len(futs) * CHUNK)
            for res in results:
                for idx, phrase in res:
                    if len(lines) >= job["target"]:
                        break
                    lines.append(phrase)
                    last_idx = idx
            job["scanned"] = pos - start
            job["found"] = len(lines)
        finished_all = pos >= total and len(lines) < job["target"]
        job["next_index"] = (total if finished_all else last_idx + 1) + 1
        job["exhausted"] = finished_all
        if job["cancel"]:
            job["status"] = "cancelled"
            return
        _finish(job, lines)
    except Exception as exc:  # noqa: BLE001
        global _pool
        _pool = None
        job["status"] = "error"
        job["error"] = str(exc)


@router.post("/filter-generated")
async def filter_generated(body: GenFilterInput):
    words = [w.lower() for w in _clean(body.words)]
    invalid = sorted({w for w in words if w not in WORD_INDEX})
    if invalid:
        raise HTTPException(
            status_code=422,
            detail="Estas palavras não estão na lista BIP-39 (inglês): " + ", ".join(invalid),
        )
    total = _total(words)
    if body.start_index > total:
        raise HTTPException(status_code=422, detail=f"A posição máxima é {total}.")
    job = _new_job("generated", body.part_size, body.parts * body.part_size)
    job["total"] = total
    job["start_index"] = body.start_index
    asyncio.create_task(_run_generated(job, words, body.shuffle, body.start_index - 1))
    return _public(job)


def _filter_text(text: str) -> tuple:
    seen, valid, total_lines = set(), [], 0
    for line in text.splitlines():
        line = " ".join(line.lower().split())
        if not line:
            continue
        total_lines += 1
        if line not in seen and phrase_valid(line):
            seen.add(line)
            valid.append(line)
    return valid, total_lines


@router.post("/filter-upload")
async def filter_upload(
    part_size: int = Form(1000),
    text: str = Form(""),
    file: Optional[UploadFile] = File(None),
):
    if part_size not in (1000, 5000, 10000, 20000, 30000, 50000, 100000):
        raise HTTPException(status_code=422, detail="Tamanho de arquivo inválido.")
    if file is not None:
        text = (await file.read()).decode("utf-8", errors="ignore")
    if not text.strip():
        raise HTTPException(status_code=422, detail="Envie um .txt ou cole frases (uma por linha).")
    job = _new_job("upload", part_size, 0)
    valid, total_lines = await asyncio.get_running_loop().run_in_executor(None, _filter_text, text)
    job["scanned"] = total_lines
    job["total"] = total_lines
    _finish(job, valid)
    return _public(job)


def _public(job: dict) -> dict:
    return {k: v for k, v in job.items() if k not in ("created", "cancel")}


def _get(jid: str) -> dict:
    job = JOBS.get(jid)
    if not job:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada (expirou). Gere novamente.")
    return job


@router.get("/jobs/{jid}")
async def job_status(jid: str):
    return _public(_get(jid))


@router.post("/jobs/{jid}/cancel")
async def job_cancel(jid: str):
    _get(jid)["cancel"] = True
    return {"ok": True}


def _part_lines(job: dict, part: int) -> List[str]:
    if job["status"] != "done" or part < 1 or part > job["parts"]:
        raise HTTPException(status_code=404, detail="Arquivo inexistente.")
    lines = (JOBS_DIR / f"{job['id']}.txt").read_text().splitlines()
    size = job["part_size"]
    return lines[(part - 1) * size: part * size]


@router.get("/jobs/{jid}/parts/{part}")
async def download_part(jid: str, part: int):
    job = _get(jid)
    lines = _part_lines(job, part)
    return Response(
        "\n".join(lines) + "\n",
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="bip39_validas_{job["part_size"]}_{part}.txt"'},
    )


@router.get("/jobs/{jid}/zip")
async def download_zip(jid: str):
    job = _get(jid)
    if job["status"] != "done":
        raise HTTPException(status_code=404, detail="Tarefa não concluída.")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in range(1, job["parts"] + 1):
            z.writestr(f"bip39_validas_{job['part_size']}_{p}.txt", "\n".join(_part_lines(job, p)) + "\n")
    return Response(
        buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="bip39_validas.zip"'},
    )
