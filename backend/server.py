import asyncio
from contextlib import suppress
import math
import hashlib
from collections import Counter
from fastapi import FastAPI, APIRouter, Query, HTTPException
from fastapi.responses import PlainTextResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING, IndexModel
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Literal
import uuid
from datetime import datetime, timezone


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# One entry per collection: every field a route filters, sorts or dedupes on. Add the index in the same edit as the query.
INDEXES: dict[str, list[IndexModel]] = {
    "status_checks": [
        IndexModel([("id", ASCENDING)], name="id", unique=True),
        IndexModel([("timestamp", DESCENDING)], name="timestamp_desc"),
    ],
}


async def ensure_indexes() -> None:
    for collection, models in INDEXES.items():
        for model in models:  # one at a time so a bad spec skips only itself
            try:
                await db[collection].create_indexes([model])
            except Exception as exc:  # never block boot on an index; the log line names what to fix
                logging.getLogger(__name__).error("ensure_indexes(%s.%s): %s", collection, model.document["name"], exc)

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")


# Define Models
class StatusCheck(BaseModel):
    model_config = ConfigDict(extra="ignore")  # Ignore MongoDB's _id field
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    client_name: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class StatusCheckCreate(BaseModel):
    client_name: str

# Add your routes to the router instead of directly to app
@api_router.get("/")
async def root():
    return {"message": "Hello World"}

@api_router.post("/status", response_model=StatusCheck)
async def create_status_check(input: StatusCheckCreate):
    status_dict = input.model_dump()
    status_obj = StatusCheck(**status_dict)
    
    # Convert to dict and serialize datetime to ISO string for MongoDB
    doc = status_obj.model_dump()
    doc['timestamp'] = doc['timestamp'].isoformat()
    
    _ = await db.status_checks.insert_one(doc)
    return status_obj

@api_router.get("/status", response_model=List[StatusCheck])
async def get_status_checks(limit: int = Query(20, ge=1, le=100)):
    # Exclude MongoDB's _id field from the query results
    status_checks = await db.status_checks.find({}, {"_id": 0}).sort("timestamp", -1).limit(limit).to_list(limit)
    
    # Convert ISO string timestamps back to datetime objects
    for check in status_checks:
        if isinstance(check['timestamp'], str):
            check['timestamp'] = datetime.fromisoformat(check['timestamp'])
    
    return status_checks

class WordsInput(BaseModel):
    words: List[str] = Field(min_length=12, max_length=12)
    shuffle: bool = True
    block_size: Literal[1000, 5000, 10000, 20000, 30000, 50000, 100000] = 1000


class BlockInput(WordsInput):
    block: int = Field(ge=1)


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


def _unrank(words: List[str], k: int) -> List[int]:
    order = list(dict.fromkeys(words))
    counts = [words.count(w) for w in order]
    n = len(words)
    ways_total = _total(words)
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


def _build_block(words: List[str], block: int, size: int, shuffle: bool = True) -> dict:
    total = _total(words)
    total_blocks = -(-total // size)
    if block > total_blocks:
        raise HTTPException(status_code=404, detail=f"O bloco máximo é {total_blocks}.")
    start = (block - 1) * size
    order = list(dict.fromkeys(words))
    count = min(size, total - start)
    phrases = []
    if shuffle:
        permute = _make_shuffler(words, total)
        for j in range(count):
            phrases.append(" ".join(order[i] for i in _unrank(words, permute(start + j))))
    else:
        perm = _unrank(words, start)
        for _ in range(count):
            phrases.append(" ".join(order[i] for i in perm))
            if not _next_perm(perm):
                break
    return {"block": block, "total_blocks": total_blocks, "block_size": size, "start_index": start + 1, "phrases": phrases}


@api_router.post("/combos/info")
async def combos_info(body: WordsInput):
    words = _clean(body.words)
    total = _total(words)
    return {
        "total": str(total),
        "total_blocks": str(-(-total // body.block_size)),
        "block_size": body.block_size,
        "repeated_words": [w for w, c in Counter(words).items() if c > 1],
    }


@api_router.post("/combos/block")
async def combos_block(body: BlockInput):
    return _build_block(_clean(body.words), body.block, body.block_size, body.shuffle)


@api_router.post("/combos/download")
async def combos_download(body: BlockInput):
    data = _build_block(_clean(body.words), body.block, body.block_size, body.shuffle)
    return PlainTextResponse(
        "\n".join(data["phrases"]) + "\n",
        headers={"Content-Disposition": f'attachment; filename="bloco_{body.block_size}_{body.block}.txt"'},
    )


# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("startup")
async def start_index_build():
    app.state.index_task = asyncio.create_task(ensure_indexes())  # background: a big index build must not block boot

@app.on_event("shutdown")
async def shutdown_db_client():
    app.state.index_task.cancel()  # stop a build still running before its client closes
    with suppress(asyncio.CancelledError):
        await app.state.index_task
    client.close()