"""Measure how fast recovery runs: per strategy, per optimizer batch, and through the API.

Usage (from the repo root):
    cd backend && python ../scripts/timing.py

Runs the same ten ground stops as benchmark.py, several times each, and prints
median and p95 times. Numbers depend on your machine, so the README states
what hardware they came from.
"""
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from benchmark import SCENARIOS  # noqa: E402
from app.recovery import strategies  # noqa: E402
from app.recovery.scenario import build_scenario, fresh_copy  # noqa: E402

REPEATS = 5


def pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def time_strategies() -> dict[str, list[float]]:
    """Wall-clock time to plan a full disrupted day, for each strategy."""
    runs = {
        "Hold the plan": lambda l, c: strategies.original_plan(l, c),
        "Greedy": lambda l, c: strategies.greedy(l, c),
        "Optimizer + delay model": lambda l, c: strategies.optimized(l, c, use_risk=True),
    }
    times = {name: [] for name in runs}
    for start, end, reserves in SCENARIOS:
        legs, crews = build_scenario(start * 60, end * 60, reserves)
        for name, fn in runs.items():
            for _ in range(REPEATS):
                l, c = fresh_copy(legs, crews)
                t0 = time.perf_counter()
                fn(l, c)
                times[name].append((time.perf_counter() - t0) * 1000)
    return times


def time_batches() -> list[float]:
    """Time of each hourly CP-SAT solve inside the optimizer."""
    solve_times: list[float] = []
    original = strategies.cp_model.CpSolver.Solve

    def timed_solve(self, *args, **kwargs):
        t0 = time.perf_counter()
        result = original(self, *args, **kwargs)
        solve_times.append((time.perf_counter() - t0) * 1000)
        return result

    strategies.cp_model.CpSolver.Solve = timed_solve
    try:
        for start, end, reserves in SCENARIOS:
            legs, crews = build_scenario(start * 60, end * 60, reserves)
            strategies.optimized(*fresh_copy(legs, crews), use_risk=True)
    finally:
        strategies.cp_model.CpSolver.Solve = original
    return solve_times


def time_api() -> list[float]:
    """End-to-end POST /api/simulate: builds the day, runs all strategies, scores them."""
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    client.post("/api/simulate", json={})  # warm-up: loads the model once
    times = []
    for start, end, reserves in SCENARIOS:
        body = {"ground_stop_start": start, "ground_stop_end": end, "reserve_crews": reserves}
        t0 = time.perf_counter()
        r = client.post("/api/simulate", json=body)
        times.append((time.perf_counter() - t0) * 1000)
        r.raise_for_status()
    return times


def row(name: str, values: list[float]) -> None:
    print(f"  {name:<28}{statistics.median(values):>9.1f}{pct(values, 0.95):>9.1f}{max(values):>9.1f}")


def main() -> None:
    print(f"Machine: {platform.processor() or platform.machine()}, Python {platform.python_version()}")
    print(f"\n{'':<30}{'median':>9}{'p95':>9}{'max':>9}   (milliseconds)")
    print("Plan a full disrupted day")
    for name, values in time_strategies().items():
        row(name, values)
    print("Optimizer internals")
    row("One hourly CP-SAT solve", time_batches())
    print("Through the API")
    row("POST /api/simulate", time_api())


if __name__ == "__main__":
    main()
