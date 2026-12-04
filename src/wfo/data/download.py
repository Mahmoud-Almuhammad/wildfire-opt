"""Cached HTTP downloads that leave a provenance record next to each file.

``fetch(url, dest)`` downloads once; later calls reuse the file unless
``refresh=True``. Every downloaded file ``x`` gets ``x.source.json`` with the
URL, UTC download time, size, sha256 and the server's Last-Modified header,
which is what docs/data_log.md and the build manifest report.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from wfo.config import DownloadConfig

log = logging.getLogger(__name__)

SIDECAR_SUFFIX = ".source.json"
_CHUNK_BYTES = 1 << 20  # streaming buffer size (I/O tuning, not a model parameter)
_HTTP_NOT_FOUND = 404


class NotFoundError(FileNotFoundError):
    """The server answered 404 (e.g. a DEM tile that is entirely sea)."""


class DownloadDisabledError(FileNotFoundError):
    """A file is missing and downloads are disabled (--no-download)."""


def sidecar_path(dest: Path) -> Path:
    return dest.with_name(dest.name + SIDECAR_SUFFIX)


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(_CHUNK_BYTES), b""):
            h.update(chunk)
    return h.hexdigest()


def file_record(path: Path) -> dict:
    """Provenance record for ``path``: the sidecar if present, else size + hash only."""
    side = sidecar_path(path)
    if side.is_file():
        return json.loads(side.read_text(encoding="utf-8"))
    return {
        "url": None,
        "file": path.name,
        "downloaded_utc": None,
        "note": "file was placed manually (no download record)",
        "bytes": path.stat().st_size,
        "sha256": sha256_of(path),
    }


def write_record(path: Path, record: dict) -> None:
    sidecar_path(path).write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")


def fetch(
    url: str,
    dest: str | Path,
    dl: DownloadConfig,
    *,
    refresh: bool = False,
    offline: bool = False,
) -> dict:
    """Download ``url`` to ``dest`` (unless cached) and return its provenance record."""
    dest = Path(dest)
    if dest.is_file() and not refresh:
        return file_record(dest)
    if offline:
        raise DownloadDisabledError(f"{dest} is missing and downloads are disabled (--no-download). Source: {url}")

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    for attempt in range(1, dl.max_retries + 1):
        try:
            with requests.get(url, stream=True, timeout=dl.timeout_s) as r:
                if r.status_code == _HTTP_NOT_FOUND:
                    raise NotFoundError(f"{url}: 404 Not Found")
                r.raise_for_status()
                last_modified = r.headers.get("Last-Modified")
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(_CHUNK_BYTES):
                        f.write(chunk)
            break
        except NotFoundError:
            raise
        except (requests.RequestException, OSError) as exc:
            if attempt == dl.max_retries:
                raise
            wait = dl.retry_backoff_s * 2 ** (attempt - 1)
            log.warning("download failed (%s), retry %d/%d in %.0f s: %s", exc, attempt, dl.max_retries, wait, url)
            time.sleep(wait)
    tmp.replace(dest)

    record = {
        "url": url,
        "file": dest.name,
        "downloaded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "last_modified": last_modified,
        "bytes": dest.stat().st_size,
        "sha256": sha256_of(dest),
    }
    write_record(dest, record)
    log.info("downloaded %s (%d bytes)", dest.name, record["bytes"])
    return record
