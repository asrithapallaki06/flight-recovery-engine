"""Tune how the optimizer uses the delay model, without tuning to the reported results.

Usage (from the repo root):
    cd backend && python ../scripts/tune_cushion.py

1. Tries every cushion size and penalty on a TUNING set of ten ground stops.
2. Picks the setting with the fewest cancellations there.
3. Reports that setting on benchmark.py's ten ground stops, which it never saw while tuning.
"""
import itertools
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from benchmark import SCENARIOS as TEST_SCENARIOS  # noqa: E402
from app.recovery.scenario import build_scenario, fresh_copy  # noqa: E402
from app.recovery.strategies import optimized  # noqa: E402

# Different start times, lengths and reserve counts from benchmark.py.
TUNE_SCENARIOS = [
    (14, 16, 5), (12, 15, 2), (15, 18, 5), (13, 17, 7), (16, 18, 3),
    (11, 15, 6), (14, 18, 4), (12, 16, 0), (17, 19, 5), (13, 15, 8),
]
assert not set(TUNE_SCENARIOS) & set(TEST_SCENARIOS), "tuning and test storms must differ"

CUSHIONS = [10, 20, 30, 45, 60]
PENALTIES = [25, 50, 100, 200, 400]


def cancellations(scenarios, **settings) -> int:
    total = 0
    for start, end, reserves in scenarios:
        legs, crews = build_scenario(start * 60, end * 60, reserves)
        plan = optimized(*fresh_copy(legs, crews), **settings)
        total += sum(a.crew_id is None for a in plan)
    return total


def main() -> None:
    no_model = cancellations(TUNE_SCENARIOS, use_risk=False)
    print(f"Tuning storms, optimizer without the delay model: {no_model} cancelled\n")
    print(f"{'cushion':>8}{'penalty':>9}{'cancelled':>11}")
    results = {}
    for cushion, penalty in itertools.product(CUSHIONS, PENALTIES):
        n = cancellations(TUNE_SCENARIOS, use_risk=True, cushion_minutes=cushion, cushion_penalty=penalty)
        results[(cushion, penalty)] = n
        print(f"{cushion:>8}{penalty:>9}{n:>11}")
    # Fewest cancellations; on a tie, the gentler setting (smaller penalty, then cushion).
    best = min(results, key=lambda k: (results[k], k[1], k[0]))
    print(f"\nBest on tuning storms: cushion {best[0]} min, penalty {best[1]} -> {results[best]} cancelled "
          f"(vs {no_model} without the model)")

    test_without = cancellations(TEST_SCENARIOS, use_risk=False)
    test_with = cancellations(TEST_SCENARIOS, use_risk=True, cushion_minutes=best[0], cushion_penalty=best[1])
    print("\nReported storms (benchmark.py's ten, never used for tuning):")
    print(f"  Optimizer without delay model: {test_without} cancelled")
    print(f"  Optimizer + delay model:       {test_with} cancelled")
    verdict = "helps" if test_with < test_without else "does not help" if test_with > test_without else "ties"
    print(f"  The delay model {verdict} on unseen storms.")


if __name__ == "__main__":
    main()
