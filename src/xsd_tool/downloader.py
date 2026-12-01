"""Download XML files listed in a CSV (name,url)."""

from __future__ import annotations

import asyncio
import csv
import re
from dataclasses import dataclass
from pathlib import Path

import httpx

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def safe_name(name: str) -> str:
    """File name from a CSV label; never a path (no '..', no slashes)."""
    cleaned = _SAFE.sub("_", name.strip()).strip("._")
    return cleaned or "feed"


@dataclass
class DownloadResult:
    name: str
    url: str
    path: Path | None
    error: str | None = None
    seconds: float = 0.0


def read_sources(csv_path: Path) -> list[tuple[str, str]]:
    with csv_path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.reader(handle))
    sources = []
    for row in rows[1:]:  # header: name,url
        if len(row) >= 2 and row[1].strip().startswith(("http://", "https://")):
            sources.append((safe_name(row[0]), row[1].strip()))
    return sources


async def download_all(
    sources: list[tuple[str, str]],
    output_dir: Path,
    concurrency: int = 4,
    timeout: float = 30.0,
    client: httpx.AsyncClient | None = None,
) -> list[DownloadResult]:
    output_dir.mkdir(parents=True, exist_ok=True)
    limit = asyncio.Semaphore(concurrency)
    own_client = client is None
    client = client or httpx.AsyncClient(
        timeout=timeout, follow_redirects=True, headers={"User-Agent": "xsd-tool"}
    )

    async def fetch(name: str, url: str) -> DownloadResult:
        async with limit:
            loop = asyncio.get_running_loop()
            started = loop.time()
            try:
                response = await client.get(url)
                response.raise_for_status()
            except httpx.HTTPError as exc:
                return DownloadResult(name, url, None, str(exc), loop.time() - started)
            path = output_dir / f"{name}.xml"
            path.write_bytes(response.content)
            return DownloadResult(name, url, path, None, loop.time() - started)

    try:
        return await asyncio.gather(*(fetch(n, u) for n, u in sources))
    finally:
        if own_client:
            await client.aclose()
