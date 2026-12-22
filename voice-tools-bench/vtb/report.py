import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev

from .data import load_cases
from .grade import can_overclaim, grade


def load_answers(path, cases):
    rows = [json.loads(line) for line in Path(path).read_text("utf-8").splitlines() if line.strip()]
    unknown = {r["id"] for r in rows} - cases.keys()
    if unknown:
        raise SystemExit(f"{path} has ids that are not in this version of the cases: {', '.join(sorted(unknown)[:5])}")
    return rows


def percent(values):
    return f"{100 * mean(values):5.1f}%  ({sum(values)}/{len(values)})" if values else "    -"


def quantile(values, q):
    values = sorted(values)
    return values[max(0, math.ceil(q * len(values)) - 1)]


def score(path, show_failures=False):
    cases = load_cases()
    rows = load_answers(path, cases)
    groups, by_agent, every_try = defaultdict(list), defaultdict(list), defaultdict(list)
    calls, claims, spoken, failures = [], [], [], []

    for row in rows:
        case = cases[row["id"]]
        result = grade(case, row)
        passed = result["passed"]
        groups[case["group"]].append(passed)
        by_agent[case["agent"]].append(passed)
        every_try[case["id"]].append(passed)
        if case["expect"]["calls"]:
            calls.append(passed)
        if can_overclaim(case):
            claims.append(bool(result["claims"]))
        if row.get("text"):
            spoken.append(not result["spoken"])
        if not passed:
            failures.append((row["id"], row.get("try", 1), result["errors"]))

    print(f"{path}: {len(rows)} answers, {len(every_try)} of {len(cases)} cases\n")
    print(f"all turns           {percent([p for ps in groups.values() for p in ps])}")
    print(f"passed every try    {percent([all(ps) for ps in every_try.values()])}")
    print(f"tool call turns     {percent(calls)}")
    print(f"false 'done'        {percent(claims)}")
    print(f"speakable replies   {percent(spoken)}")
    times = [r["first_token_ms"] for r in rows if r.get("first_token_ms") is not None]
    if times:
        print(f"first token         median {quantile(times, 0.5)} ms, p95 {quantile(times, 0.95)} ms")
    cut = sum(r.get("finish_reason") == "length" for r in rows)
    if cut:
        print(f"cut off             {cut} answers hit the token limit")

    for title, table in (("by group", groups), ("by agent", by_agent)):
        print(f"\n{title}")
        for name, passes in sorted(table.items(), key=lambda kv: mean(kv[1])):
            print(f"  {name:16s}{percent(passes)}")

    if show_failures:
        print("\nfailures")
        for case_id, n, errors in sorted(failures):
            print(f"  {case_id} #{n}: {'; '.join(errors)}")


def compare(path_a, path_b):
    """Paired difference over the cases both files answered."""
    cases = load_cases()
    rates = []
    for path in (path_a, path_b):
        passes = defaultdict(list)
        for row in load_answers(path, cases):
            passes[row["id"]].append(grade(cases[row["id"]], row)["passed"])
        rates.append({case_id: mean(p) for case_id, p in passes.items()})
    a, b = rates
    shared = sorted(a.keys() & b.keys())
    if len(shared) < 2:
        raise SystemExit("the two files share fewer than two cases")

    def line(name, ids):
        diffs = [a[i] - b[i] for i in ids]
        half = 1.96 * stdev(diffs) / math.sqrt(len(diffs)) if len(diffs) > 1 else float("nan")
        print(
            f"{name:16s}{100 * mean(a[i] for i in ids):6.1f}{100 * mean(b[i] for i in ids):8.1f}"
            f"{100 * mean(diffs):+8.1f}  +/- {100 * half:.1f}   n={len(ids)}"
        )

    print(f"a = {path_a}\nb = {path_b}\n")
    print(f"{'':16s}{'a':>6}{'b':>8}{'a - b':>8}")
    line("all turns", shared)
    line("tool call turns", [i for i in shared if cases[i]["expect"]["calls"]])
    for group in sorted({cases[i]["group"] for i in shared}):
        line(f"  {group}", [i for i in shared if cases[i]["group"] == group])
