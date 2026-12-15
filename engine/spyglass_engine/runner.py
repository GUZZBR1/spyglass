"""Runs one job sent by the API: fetch inputs, annotate, send the dataset back.

Local development: RUNNER_SECRET=... python -m spyglass_engine.runner   (real SAM 3, CPU or GPU)
"""

import json
import os
import shutil
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _call(job, method, path, data=None, headers=None, timeout=300):
    request = urllib.request.Request(f"{job['api']}/internal/jobs/{job['id']}/{path}", data=data, method=method,
                                     headers={"Authorization": f"Bearer {job['secret']}", "User-Agent": "spyglass-runner", **(headers or {})})
    return urllib.request.urlopen(request, timeout=timeout)


def _upload(job, output, path):
    relative = urllib.parse.quote(path.relative_to(output).as_posix())
    for attempt in range(3):
        try:
            return _call(job, "PUT", f"outputs/{relative}", path.read_bytes()).close()
        except urllib.error.HTTPError as error:
            if error.code < 500 or attempt == 2:
                raise
        except OSError:
            if attempt == 2:
                raise
        time.sleep(2 ** attempt)


class _Progress:
    """Tells the API how far the job is, from its own thread.

    Only the newest value is sent, at most once per `interval`. Inference never waits for
    it and no failure here reaches the job: an API without the route simply answers 404.
    """

    def __init__(self, job, interval=2.0):
        self.job, self.interval, self.latest = job, interval, None
        self.changed, self.stopped = threading.Event(), threading.Event()
        threading.Thread(target=self._send, name="spyglass-progress", daemon=True).start()

    def __call__(self, stage, processed, total, failed):
        self.latest = {"stage": stage, "frames_processed": processed, "frames_total": total, "frames_failed": failed}
        self.changed.set()

    def _send(self):
        while True:
            self.changed.wait()
            self.changed.clear()
            if self.stopped.is_set():
                return
            try:
                _call(self.job, "POST", "progress", json.dumps(self.latest).encode(),
                      {"Content-Type": "application/json"}, timeout=5).close()
            except Exception:
                pass
            if self.stopped.wait(self.interval):
                return

    def close(self):
        """Stops sending and returns the last value, which travels with `done`."""
        self.stopped.set()
        self.changed.set()
        return self.latest


def _execute(job, produce):
    """Download inputs, let produce(inputs, output, on_progress) build outputs + report, upload, report back."""
    with tempfile.TemporaryDirectory(prefix="spyglass-job-") as tmp:
        inputs, output = Path(tmp) / "in", Path(tmp) / "out"
        inputs.mkdir()
        progress = _Progress(job)
        try:
            for name in job["files"]:
                if Path(name).name != name:
                    raise ValueError("unsafe file name")
                with _call(job, "GET", f"inputs/{urllib.parse.quote(name)}") as response, open(inputs / name, "wb") as file:
                    shutil.copyfileobj(response, file)
            report = produce(inputs, output, progress)
            with ThreadPoolExecutor(8) as pool:  # thousands of small files; one at a time takes minutes
                list(pool.map(lambda path: _upload(job, output, path), sorted(p for p in output.rglob("*") if p.is_file())))
            result = {"report": report}
        except Exception as error:
            print(f"job {job['id']} failed: {type(error).__name__}: {error}")
            result = {"error": f"{type(error).__name__}: processing failed"}
        last = progress.close()
        if last:
            result["progress"] = last
        try:
            _call(job, "POST", "done", json.dumps(result).encode(), {"Content-Type": "application/json"}).close()
        except urllib.error.HTTPError as error:
            if error.code != 409:  # 409: the job was cancelled or timed out meanwhile; nothing to report
                raise


def run_job(job, predict):
    # Lazy: the discover app imports this module for run_discover_job, and its
    # image must not need the annotate/export stack (cv2, pycocotools).
    from .pipeline import annotate

    config = job["config"]
    _execute(job, lambda inputs, output, on_progress: annotate(
        [inputs], config["objects"], output, predict, config["format"],
        config["frames"], config["interval"], config["dedup"], on_progress=on_progress))


def run_discover_job(job, caption, extract, caption_batch=None, batch_size=8, caption_config=None):
    from .discover import discover

    config = job["config"]
    _execute(job, lambda inputs, output, on_progress: discover(
        inputs, output, caption, extract, config.get("frames", 20),
        on_progress=on_progress, caption_batch=caption_batch, batch_size=batch_size,
        caption_config=caption_config))


def main():
    from .model import Sam3

    secret, model, lock = os.environ["RUNNER_SECRET"], Sam3(), threading.Lock()

    def work(job):
        with lock:  # one inference at a time
            run_job(job, model)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.headers.get("Authorization") != f"Bearer {secret}":
                self.send_response(401)
                return self.end_headers()
            from .payload import validate_job

            try:
                job = validate_job(json.loads(self.rfile.read(int(self.headers["Content-Length"]))), "annotate")
            except (ValueError, KeyError) as error:  # payload.PayloadError is a ValueError
                self.send_response(400)
                self.end_headers()
                self.wfile.write(str(error).encode())
                return
            threading.Thread(target=work, args=(job,), daemon=True).start()
            self.send_response(202)
            self.end_headers()

    port = int(os.environ.get("RUNNER_PORT", "8788"))
    print(f"runner ready on 127.0.0.1:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
