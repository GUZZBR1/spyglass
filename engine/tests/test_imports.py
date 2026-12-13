"""The discover Modal image must import its entrypoint without the
annotate/export stack. Regression: runner -> pipeline -> export -> cv2
crashed every discover job on import (ModuleNotFoundError), leaving jobs
queued until the API queue limit refunded them."""

import os
import subprocess
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parent.parent


def test_discover_entrypoint_imports_without_cv2_or_pycocotools():
    code = (
        "import sys\n"
        # Simulate an image where the annotate/export deps are absent.
        "for name in ('cv2', 'pycocotools', 'pycocotools.mask'):\n"
        "    sys.modules[name] = None\n"
        "from spyglass_engine.runner import run_discover_job\n"
        "from spyglass_engine import pipeline\n"
        "assert 'spyglass_engine.export' not in sys.modules\n"
        "print('ok')\n"
    )
    env = {**os.environ, "PYTHONPATH": str(ENGINE)}
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"
