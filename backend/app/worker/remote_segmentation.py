"""Remote GPU segmentation client (Kaggle notebook running kaggle/seg_server.py; docs/KAGGLE_GPU.md).

SEGMENTATION_BACKEND=local (default): the worker runs the model itself, as before.
SEGMENTATION_BACKEND=remote: the worker sends the loaded mesh to the remote server and polls for the result.
If the server cannot be reached (Kaggle session off, URL expired), the job runs locally instead when
REMOTE_SEG_FALLBACK=local (default), or fails with a readable reason when REMOTE_SEG_FALLBACK=fail.

The server URL changes every Kaggle session, so it can be set at runtime without a restart:
  python -m app.scripts.remote_seg set-url https://xxxx.trycloudflare.com   (stored in Redis)
REMOTE_SEG_URL in .env is the default when nothing is stored. The token is only read from .env.

Checks on every result: same protocol, the approved epoch 35 checkpoint (version string carries epoch, step and
SHA-256 prefix), and the face hash of the mesh the server labelled equals the PC's mesh (so labels line up
with the original face order).
"""
import io
import json
import logging
import time
from types import SimpleNamespace

import numpy as np

from ..config import get_settings

log = logging.getLogger(__name__)
REDIS_URL_KEY = "remote_seg:url"
PROTOCOL = 1
POLL_S = 2.0
HTTP_TIMEOUT_S = 60


class RemoteUnavailable(Exception):
    """The remote server could not be reached or refused us; the caller may fall back to local."""


def _redis():
    import redis
    return redis.Redis.from_url(get_settings().redis_url, socket_timeout=5)


def get_url() -> str:
    try:
        v = _redis().get(REDIS_URL_KEY)
        if v:
            return v.decode().rstrip("/")
    except Exception as e:  # Redis trouble must not stop segmentation
        log.warning("could not read %s from Redis: %s", REDIS_URL_KEY, e)
    return get_settings().remote_seg_url.rstrip("/")


def set_url(url: str | None) -> None:
    r = _redis()
    if url:
        r.set(REDIS_URL_KEY, url.rstrip("/"))
    else:
        r.delete(REDIS_URL_KEY)


def expected_version_marker() -> str:
    from dental_ai.checkpoint import EXPECTED_EPOCH, EXPECTED_GLOBAL_STEP
    return f"e{EXPECTED_EPOCH} s{EXPECTED_GLOBAL_STEP} sha256:{get_settings().model_sha256[:12]}"


class Response:
    def __init__(self, status_code: int, content: bytes):
        self.status_code, self.content = status_code, content

    @property
    def text(self) -> str:
        return self.content.decode(errors="replace")

    def json(self):
        return json.loads(self.content)


class RemoteClient:
    def __init__(self, url: str, token: str):
        if not url:
            raise RemoteUnavailable("no remote segmentation URL is set")
        if not url.startswith(("https://", "http://")):
            raise RemoteUnavailable(f"remote segmentation URL must start with https:// ({url!r})")
        if len(token) < 32:
            raise RemoteUnavailable("REMOTE_SEG_TOKEN is missing or shorter than 32 characters")
        self.url = url.rstrip("/")
        self.token = token

    def _req(self, method: str, path: str, data: bytes | None = None) -> Response:
        """Standard library HTTP (the worker image gets no new dependencies; code-only updates on the PC)."""
        import urllib.error
        import urllib.request
        headers = {"Authorization": f"Bearer {self.token}", "User-Agent": "dental-cad-worker"}
        if data is not None:
            headers["Content-Type"] = "application/octet-stream"
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as r:
                resp = Response(r.status, r.read())
        except urllib.error.HTTPError as e:
            resp = Response(e.code, e.read() or b"")
        except (urllib.error.URLError, OSError) as e:
            raise RemoteUnavailable(f"remote segmentation server not reachable ({e})") from e
        if resp.status_code == 401:
            raise RemoteUnavailable("remote segmentation server refused the token (check REMOTE_SEG_TOKEN)")
        if resp.status_code >= 500 or resp.status_code in (404, 429):
            raise RemoteUnavailable(f"remote segmentation server answered HTTP {resp.status_code}")
        return resp

    def health(self) -> dict:
        r = self._req("GET", "/health")
        try:
            h = r.json()
        except ValueError as e:  # json.JSONDecodeError is a ValueError
            raise RemoteUnavailable("remote server did not answer like a segmentation server") from e
        if h.get("protocol") != PROTOCOL:
            raise RemoteUnavailable(f"remote server protocol {h.get('protocol')} != {PROTOCOL}")
        if expected_version_marker() not in str(h.get("model_version", "")):
            raise RemoteUnavailable(f"remote server runs an unapproved model: {h.get('model_version')}")
        return h

    def segment(self, V: np.ndarray, F: np.ndarray, jaw: str, on_progress=None) -> SimpleNamespace:
        from dental_ai.io import faces_hash
        buf = io.BytesIO()
        np.savez_compressed(buf, V=np.asarray(V, np.float64), F=np.asarray(F, np.int64), jaw=np.array(jaw))
        r = self._req("POST", "/jobs", data=buf.getvalue())
        if r.status_code != 202:
            raise RuntimeError(f"remote server rejected the scan: HTTP {r.status_code} {r.text[:200]}")
        job_id = r.json()["id"]
        last = -1
        while True:
            st = self._req("GET", f"/jobs/{job_id}").json()
            if st["status"] == "failed":
                raise RuntimeError(f"remote segmentation failed: {st.get('error')}")
            if st["status"] == "done":
                break
            if on_progress and st.get("passes", 0) != last:
                last = st.get("passes", 0)
                on_progress(st["status"], last)
            time.sleep(POLL_S)
        r = self._req("GET", f"/jobs/{job_id}/result")
        if r.status_code != 200:
            raise RemoteUnavailable(f"could not fetch the remote result: HTTP {r.status_code}")
        z = np.load(io.BytesIO(r.content), allow_pickle=False)
        meta = json.loads(z["meta_json"].tobytes().decode())
        if meta.get("protocol") != PROTOCOL:
            raise RuntimeError("remote result has an unknown protocol")
        if expected_version_marker() not in meta.get("model_version", ""):
            raise RuntimeError(f"remote result came from an unapproved model: {meta.get('model_version')}")
        if meta.get("faces_sha256") != faces_hash(F):
            raise RuntimeError("remote result belongs to a different mesh (face hash mismatch)")
        n = len(F)
        arrays = {k: z[k] for k in ("labels", "labels_raw", "confidence", "excluded")}
        if any(len(a) != n for a in arrays.values()):
            raise RuntimeError("remote result has the wrong number of faces")
        summary = meta["summary"]
        summary["segmentation_backend"] = "remote"
        summary["remote"] = {"gpu": meta.get("gpu"), "torch": meta.get("torch"), "url_host": self.url.split("/")[2]}
        return SimpleNamespace(labels=arrays["labels"].astype(np.uint8), labels_raw=arrays["labels_raw"].astype(np.uint8),
                               confidence=arrays["confidence"].astype(np.float32),
                               excluded=arrays["excluded"].astype(bool), teeth=meta["teeth"], summary=summary,
                               model_version=meta["model_version"],
                               device=f"{meta.get('device')} ({meta.get('gpu') or 'remote'})")


def client() -> RemoteClient:
    return RemoteClient(get_url(), get_settings().remote_seg_token)
