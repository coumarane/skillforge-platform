import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/dev"))
spec = importlib.util.spec_from_file_location("perf_baseline", ROOT / "scripts/dev/perf_baseline.py")
perf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(perf)


def test_reads_fail_over_the_srs_target_and_writes_are_reference_only():
    fast = perf.summarize("read", [10.0] * 19 + [20.0], 300.0, "read")
    assert fast["p50Ms"] == 10.0 and fast["p95Ms"] == 10.0 and fast["status"] == "pass"
    slow = perf.summarize("read", [10.0] * 18 + [400.0, 500.0], 300.0, "read")
    assert slow["p95Ms"] == 400.0 and slow["status"] == "fail"
    write = perf.summarize("write", [400.0] * 10, 300.0, "write")
    assert write["status"] == "over-reference"
