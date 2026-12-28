"""HTTP client used by remote harness workers to fetch bundles and upload results."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import worker_bundle

TOKEN_HEADER = "X-DEX-Worker-Token"


class WorkerTransferError(RuntimeError):
    pass


def _url(api_url: str, path: str) -> str:
    return api_url.rstrip("/") + path


def fetch_bundle(api_url: str, token: str, job_id: str,
                 destination: str | Path) -> dict:
    url = _url(api_url, f"/api/worker/jobs/{urllib.parse.quote(job_id, safe='')}/bundle")
    request = urllib.request.Request(url, headers={TOKEN_HEADER: token})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            data = response.read()
    except urllib.error.HTTPError as error:
        raise WorkerTransferError(
            f"bundle HTTP {error.code}: {error.read()[:300].decode('utf-8', 'replace')}"
        ) from None
    except (urllib.error.URLError, OSError) as error:
        raise WorkerTransferError(f"bundle download failed: {error}") from None
    if not data:
        raise WorkerTransferError("bundle response was empty")
    return worker_bundle.extract_bundle(data, destination)


def upload_result(api_url: str, token: str, job_id: str, project_dir: str | Path,
                  run_id: str) -> dict:
    data = worker_bundle.collect_run_result(project_dir, run_id)
    url = _url(api_url, f"/api/worker/jobs/{urllib.parse.quote(job_id, safe='')}/result")
    request = urllib.request.Request(
        url, data=data, method="POST",
        headers={TOKEN_HEADER: token, "Content-Type": "application/gzip"},
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raise WorkerTransferError(
            f"result HTTP {error.code}: {error.read()[:300].decode('utf-8', 'replace')}"
        ) from None
    except (urllib.error.URLError, OSError) as error:
        raise WorkerTransferError(f"result upload failed: {error}") from None