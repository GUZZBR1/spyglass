"""The runner groups progress by time: a burst of frames is not a burst of requests."""

import time

from spyglass_engine import runner


def test_2000_frames_become_a_handful_of_requests(monkeypatch):
    sent = []

    class Reply:
        def close(self):
            pass

    monkeypatch.setattr(runner, "_call", lambda job, method, path, data=None, *a, **k: sent.append(data) or Reply())
    progress = runner._Progress({"id": "job"}, interval=0.2)
    started = time.monotonic()
    for frame in range(1, 2001):
        progress("labeling", frame, 2000, 0)
        time.sleep(0.0005)
    elapsed = time.monotonic() - started
    last = progress.close()
    assert len(sent) <= elapsed / 0.2 + 2
    assert last["frames_processed"] == 2000
