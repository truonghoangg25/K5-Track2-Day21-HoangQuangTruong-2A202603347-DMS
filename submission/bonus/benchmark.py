"""Case-level experiments on labeled, in-memory synthetic cases."""

import argparse
import json
from importlib import import_module
from pathlib import Path
from time import perf_counter

from dms_lab.base_checks import Ctx, check_events, check_landmarks, check_states


def metrics(expected, predicted):
    tp = sum(want and got for want, got in zip(expected, predicted))
    fp = sum(not want and got for want, got in zip(expected, predicted))
    tn = sum(not want and not got for want, got in zip(expected, predicted))
    fn = sum(want and not got for want, got in zip(expected, predicted))
    return dict(TP=tp, FP=fp, TN=tn, FN=fn,
                precision=tp / (tp + fp) if tp + fp else None,
                recall=tp / (tp + fn) if tp + fn else None,
                f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None)


def run(name, repeats):
    suite = import_module(f"submission.bonus.{name}.test_{name}_checker")
    cases = [(key, defect, suite.case(key)) for key, (defect, _) in suite.CASES.items()]
    base_cases = []
    for key, defect, ctx in cases:
        base = Ctx(Path("work") / "__in_memory_benchmark__", ctx.cfg)
        base.states, base.events = ctx.states, ctx.events
        base.faces, base.landmarks = ctx.faces, ctx.landmarks
        base_cases.append((key, defect, base))

    def baseline(ctx):
        if name == "geometry":
            return check_landmarks(ctx)
        return check_states(ctx) + check_events(ctx)

    def measure(fn, inputs):
        start = perf_counter()
        for _ in range(repeats):
            result = {key: sorted({i.rule_id for i in fn(ctx)}) for key, _, ctx in inputs}
        return result, round(1000 * (perf_counter() - start) / repeats, 3)

    extension, t_ext = measure(suite.EXTENSION.run, cases)
    base, t_base = measure(baseline, base_cases)
    labels = [defect for _, defect, _ in cases]
    return {
        "scope": "synthetic case-level; predicted positive = any flag (including review)",
        "repeats": repeats,
        "milliseconds_per_suite": {"extension": t_ext, "baseline": t_base},
        "extension": metrics(labels, [bool(x) for x in extension.values()]),
        "baseline": metrics(labels, [bool(x) for x in base.values()]),
        "cases": {key: {"defect": defect, "extension": extension[key], "baseline": base[key]}
                  for key, defect, _ in cases},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checker", choices=["temporal", "geometry"])
    parser.add_argument("--repeats", type=int, default=100)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    print(json.dumps(run(args.checker, args.repeats), indent=2))
