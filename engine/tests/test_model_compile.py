"""Guarded torch.compile: the lazy failure must fall back, never kill a job."""

from spyglass_engine.model import GuardedCompile, compile_enabled


class FakeTorch:
    def __init__(self, behaviour):
        self.behaviour = behaviour
        self.compile_calls = 0

    def compile(self, fn):
        self.compile_calls += 1
        if self.behaviour == "raise_on_call":
            def compiled(*args, **kwargs):
                raise RuntimeError("lazy compile boom")
            return compiled
        return lambda *args, **kwargs: ("compiled", fn(*args, **kwargs))


def test_compile_is_opt_in():
    assert not compile_enabled({})
    assert not compile_enabled({"SPYGLASS_COMPILE": "0"})
    assert compile_enabled({"SPYGLASS_COMPILE": "1"})
    assert compile_enabled({"SPYGLASS_COMPILE": " true "})


def test_successful_compile_is_used():
    wrapper = GuardedCompile(FakeTorch("ok"), lambda x: x + 1, "image_tower")
    assert wrapper(1) == ("compiled", 2)
    assert wrapper.status() == {"failed": False, "failure": None}


def test_lazy_failure_retries_eagerly_and_stays_eager():
    calls = []

    def fn(x):
        calls.append(x)
        return x + 1

    wrapper = GuardedCompile(FakeTorch("raise_on_call"), fn, "grounding_head")
    assert wrapper(1) == 2  # same call retried eagerly, result correct
    assert wrapper(2) == 3  # no second attempt at the compiled path
    assert calls == [1, 2]
    status = wrapper.status()
    assert status["failed"] is True
    assert "lazy compile boom" in status["failure"]
