"""Triton cache persistence: seed-copy, fallback, publish-missing, commit.

No GPU, no Modal: fakes stand in for the volume and first-use tracker.
The contract under test: each container compiles in a local directory
seeded from the volume (never a shared writable cache dir — see
triton-lang/triton#11512), publication only adds missing files and
never overwrites, any failure falls back to today's behaviour, and
the kill switch leaves the environment untouched.
"""

import json
import os

from spyglass_engine.timings import ContainerFirstUse
from spyglass_engine.triton_cache import CacheCommitter, cache_dir, configure


def test_cache_dir_is_namespaced_by_app_gpu_and_versions():
    path = cache_dir("discover", "T4", "2.10.0", "3.6.0")
    assert path == "/weights/triton-cache/discover-T4-torch2.10.0-triton3.6.0"
    assert cache_dir("discover", "T4", "2.11.0", "3.6.0") != path
    assert cache_dir("discover", "L4", "2.10.0", "3.6.0") != path


def test_cache_dir_sanitises_version_strings():
    path = cache_dir("discover", "T4", "2.10.0+cu128", "3.6.0")
    assert "+" not in path and path.endswith("torch2.10.0-cu128-triton3.6.0")


def _configure(tmp_path, env=None):
    (tmp_path / "volume").mkdir(exist_ok=True)
    return configure("discover", "T4", env={} if env is None else env,
                     root=str(tmp_path / "volume"),
                     local_root=str(tmp_path / "local"),
                     torch_version="2.10.0", triton_version="3.6.0",
                     log=lambda _line: None)


def test_configure_seeds_local_dir_from_volume(tmp_path):
    volume_dir = tmp_path / "volume" / "discover-T4-torch2.10.0-triton3.6.0"
    (volume_dir / "key1").mkdir(parents=True)
    (volume_dir / "key1" / "kernel.cubin").write_bytes(b"compiled")
    env = {}
    session = _configure(tmp_path, env)
    assert session is not None
    assert env["TRITON_CACHE_DIR"] == session.local_dir
    assert session.local_dir.startswith(str(tmp_path / "local"))
    assert (tmp_path / "local" / "discover-T4-torch2.10.0-triton3.6.0"
            / "key1" / "kernel.cubin").read_bytes() == b"compiled"
    assert session.seeded_files == 1


def test_configure_with_empty_volume_starts_cold_local(tmp_path):
    env = {}
    session = _configure(tmp_path, env)
    assert session is not None and session.seeded_files == 0
    assert os.path.isdir(session.local_dir)


def test_kill_switch_leaves_environment_untouched(tmp_path):
    env = {"SPYGLASS_TRITON_CACHE": "0"}
    assert _configure(tmp_path, env) is None
    assert "TRITON_CACHE_DIR" not in env
    assert not (tmp_path / "local").exists()


def test_seed_failure_falls_back_to_local_cache(tmp_path):
    # Volume root is a file: seeding must fail soft, never block startup.
    blocker = tmp_path / "volume"
    blocker.write_text("not a directory")
    env, logs = {}, []
    session = configure("discover", "T4", env=env, root=str(blocker),
                        local_root=str(tmp_path / "local"),
                        torch_version="2.10.0", triton_version="3.6.0",
                        log=logs.append)
    assert session is None
    assert "TRITON_CACHE_DIR" not in env
    assert logs and "using local cache" in logs[0]


class FakeVolume:
    def __init__(self, failures=0):
        self.commits = 0
        self.failures = failures

    def commit(self):
        self.commits += 1
        if self.failures:
            self.failures -= 1
            raise RuntimeError("volume busy")


def _attempted():
    first_use = ContainerFirstUse(load_seconds=1.0)
    first_use.mark_attempted()
    return first_use


def test_publish_adds_missing_files_and_never_overwrites(tmp_path):
    session = _configure(tmp_path)
    local = tmp_path / "local" / "discover-T4-torch2.10.0-triton3.6.0"
    (local / "key1").mkdir(parents=True)
    (local / "key1" / "kernel.cubin").write_bytes(b"new")
    volume_dir = tmp_path / "volume" / "discover-T4-torch2.10.0-triton3.6.0"
    (volume_dir / "key1").mkdir(parents=True)
    (volume_dir / "key1" / "kernel.cubin").write_bytes(b"existing")
    (local / "key2").mkdir()
    (local / "key2" / "kernel.cubin").write_bytes(b"fresh")
    volume, logs = FakeVolume(), []
    committer = CacheCommitter(volume, _attempted(), session, log=logs.append)
    assert committer.maybe_commit() is True
    assert (volume_dir / "key1" / "kernel.cubin").read_bytes() == b"existing"
    assert (volume_dir / "key2" / "kernel.cubin").read_bytes() == b"fresh"
    assert volume.commits == 1
    event = json.loads(logs[-1])
    assert event["event"] == "triton_cache_published"
    assert "publish_seconds" in event and "commit_seconds" in event
    assert committer.maybe_commit() is False  # warm jobs pay nothing


def test_no_publish_before_first_attempted_call(tmp_path):
    session = _configure(tmp_path)
    volume = FakeVolume()
    committer = CacheCommitter(volume, ContainerFirstUse(load_seconds=1.0),
                               session, log=lambda _line: None)
    assert committer.maybe_commit() is False
    assert volume.commits == 0


def test_failed_commit_is_logged_and_retried_not_fatal(tmp_path):
    session = _configure(tmp_path)
    volume, logs = FakeVolume(failures=1), []
    committer = CacheCommitter(volume, _attempted(), session, log=logs.append)
    assert committer.maybe_commit() is False
    assert logs and "will retry" in logs[0]
    assert committer.maybe_commit() is True
    assert volume.commits == 2


def test_no_session_never_commits():
    volume = FakeVolume()
    committer = CacheCommitter(volume, _attempted(), None)
    assert committer.maybe_commit() is False
    assert volume.commits == 0


def test_first_use_attempted_tracks_model_calls():
    first_use = ContainerFirstUse(load_seconds=1.0)
    assert first_use.attempted is False
    claim = first_use.begin()
    assert first_use.attempted is False  # claim alone compiles nothing
    claim.mark_attempted()
    assert first_use.attempted is True


def test_bootstrap_creates_missing_cache_root_on_mounted_volume(tmp_path):
    # First run after deploy: /weights exists, triton-cache/ does not.
    env = {}
    session = configure("discover", "T4", env=env,
                        root=str(tmp_path / "triton-cache"),
                        local_root=str(tmp_path / "local"),
                        torch_version="2.10.0", triton_version="3.6.0",
                        log=lambda _line: None)
    assert session is not None and session.seeded_files == 0
    assert (tmp_path / "triton-cache").is_dir()
    assert env["TRITON_CACHE_DIR"] == session.local_dir


def test_absent_volume_parent_still_falls_back(tmp_path):
    env, logs = {}, []
    session = configure("discover", "T4", env=env,
                        root=str(tmp_path / "nope" / "triton-cache"),
                        local_root=str(tmp_path / "local"),
                        torch_version="2.10.0", triton_version="3.6.0",
                        log=logs.append)
    assert session is None
    assert "TRITON_CACHE_DIR" not in env


def test_corrupt_persisted_entry_seeds_without_blocking(tmp_path):
    # A truncated/garbage entry must not block startup: seeding copies
    # it, Triton recompiles or errors at use, publish adds missing
    # files around it. Behaviour at generate time is exercised in the
    # isolated Modal validation.
    volume_dir = tmp_path / "volume" / "discover-T4-torch2.10.0-triton3.6.0"
    (volume_dir / "key1").mkdir(parents=True)
    (volume_dir / "key1" / "kernel.cubin").write_bytes(b"\x00garbage")
    session = _configure(tmp_path)
    assert session is not None and session.seeded_files == 1
