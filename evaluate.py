"""Compare paired, recorded short-answer traces without contacting a provider."""
import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path
from statistics import mean

POLICY = dict(min_accuracy=0.90, min_grounded=0.90, min_stability=0.95,
              max_p95_ms=800, max_mean_usd=0.003, max_grounded_drop=0.0)


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def string(s):
    return isinstance(s, str) and bool(s.strip())


def norm(s):
    return " ".join(s.casefold().split()) if s is not None else None


def unique(items):
    return isinstance(items, list) and all(map(string, items)) and len(set(items)) == len(items)


def validate(data, run):
    sources = data["sources"]
    require(isinstance(sources, dict) and all(string(k) and string(v) for k, v in sources.items()),
            "Invalid source catalog")
    require(isinstance(data["cases"], list) and data["cases"], "No cases")
    ids = set()
    for c in data["cases"]:
        key, answers, refs = c["id"], c["answers"], c["required"]
        require(string(key) and key not in ids and string(c["category"]) and string(c["question"]),
                "Duplicate or invalid case")
        ids.add(key)
        require(unique(answers) and unique(refs) and set(refs) <= sources.keys()
                and bool(answers) == bool(refs) and type(c["critical"]) is bool, f"Invalid rubric: {key}")
    require(string(run["version"]) and isinstance(run["observations"], list), "Invalid run")
    pairs = {}
    for obs in run["observations"]:
        key, rep = obs["id"], obs["repeat"]
        require(key in ids and type(rep) is int and rep > 0 and (key, rep) not in pairs,
                f"Unknown or duplicate observation: {key}/{rep}")
        require(obs["answer"] is None or string(obs["answer"]), "Use null for abstentions")
        for name in ["retrieved", "citations"]:
            require(unique(obs[name]), f"Invalid {name}")
        require(set(obs["retrieved"]) <= sources.keys(), "Unknown retrieval source")
        for name in ["latency_ms", "cost_usd"]:
            n = obs[name]
            require(type(n) in (int, float) and math.isfinite(n) and n >= 0, f"Invalid {name}")
        pairs[key, rep] = obs
    counts = Counter(k for k, rep in pairs)
    require(set(counts) == ids and len(set(counts.values())) == 1 and min(counts.values()) >= 2,
            "Provide equal repeat counts and at least two observations per case")
    return pairs


def score(c, obs):
    accepted = {norm(s) for s in c["answers"]}
    correct = norm(obs["answer"]) in (accepted or {None})
    need, cited = set(c["required"]), set(obs["citations"])
    found = set(obs["retrieved"])
    provenance = cited == need and cited <= found
    errors = []
    if not correct:
        errors.append("Expected abstention" if not accepted else "Incorrect answer")
    if not need <= cited:
        errors.append("Missing citation")
    if cited - need:
        errors.append("Unexpected citation")
    if cited - found:
        errors.append("Citation outside retrieval")
    recall = len(need.intersection(obs["retrieved"][:3])) / len(need) if need else None
    return dict(**{k: obs[k] for k in ("repeat", "answer", "retrieved", "citations", "latency_ms", "cost_usd")},
                correct=correct, grounded=correct and provenance, provenance=provenance,
                recall=recall, errors=errors)


def aggregate(rows):
    samples = [s for r in rows for s in r["samples"]]
    times = sorted(s["latency_ms"] for s in samples)
    recalls = [s["recall"] for s in samples if s["recall"] is not None]
    abstain = [s["grounded"] for r in rows if not r["answers"] for s in r["samples"]]
    return dict(accuracy=mean(s["correct"] for s in samples),
                grounded=mean(s["grounded"] for s in samples),
                citation_match=mean(s["provenance"] for s in samples),
                recall_at_3=mean(recalls) if recalls else None,
                abstention=mean(abstain) if abstain else None,
                stability=mean(r["stable"] for r in rows),
                p95_ms=times[math.ceil(.95 * len(times)) - 1],
                mean_usd=mean(s["cost_usd"] for s in samples),
                critical_failures=sum(r["critical"] and not r["passed"] for r in rows))


def evaluate(data, run):
    pairs = validate(data, run)
    groups = {c["id"]: [] for c in data["cases"]}
    for key, repeat in sorted(pairs):
        groups[key].append(pairs[key, repeat])
    rows = []
    for c in data["cases"]:
        samples = [score(c, o) for o in groups[c["id"]]]
        stable = len({(norm(s["answer"]), tuple(sorted(s["citations"]))) for s in samples}) == 1
        rows.append(dict(**c, samples=samples, stable=stable, passed=all(s["grounded"] for s in samples)))
    return dict(version=run["version"], metrics=aggregate(rows), rows=rows)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def compare(data, baseline, candidate):
    base, test = evaluate(data, baseline), evaluate(data, candidate)
    cases = []
    for a, b in zip(base["rows"], test["rows"]):
        require([s["repeat"] for s in a["samples"]] == [s["repeat"] for s in b["samples"]],
                "Mismatched repeat IDs")
        if a["passed"] != b["passed"]:
            change = "Fixed" if b["passed"] else "Regression"
        else:
            change = "Passed" if b["passed"] else "Still failing"
        cases.append(dict(**{k: b[k] for k in ("id", "category", "question", "answers", "required", "critical")},
                          change=change, baseline=a["samples"], candidate=b["samples"]))
    m, prior = test["metrics"], base["metrics"]
    checks = [
        ("Critical failures", m["critical_failures"], "<=", 0),
        ("Answer accuracy", m["accuracy"], ">=", POLICY["min_accuracy"]),
        ("Grounded pass rate", m["grounded"], ">=", POLICY["min_grounded"]),
        ("Repeat stability", m["stability"], ">=", POLICY["min_stability"]),
        ("Grounded rate drop", prior["grounded"] - m["grounded"], "<=", POLICY["max_grounded_drop"]),
        ("P95 latency (ms)", m["p95_ms"], "<=", POLICY["max_p95_ms"]),
        ("Mean cost (USD)", m["mean_usd"], "<=", POLICY["max_mean_usd"]),
    ]
    gates = [dict(name=n, actual=v, op=op, limit=t, passed=v <= t if op == "<=" else v >= t)
             for n, v, op, t in checks]
    return dict(schema=1, fingerprints={name: digest(obj) for name, obj in
                [("suite", data), ("baseline", baseline), ("candidate", candidate)]},
                decision="PASS" if all(g["passed"] for g in gates) else "HOLD",
                versions=[baseline["version"], candidate["version"]], gates=gates,
                baseline=prior, candidate=m, cases=cases, sources=data["sources"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["suite", "baseline", "candidate"]:
        parser.add_argument(name, type=Path)
    parser.add_argument("--out", type=Path, default=Path("report.json"))
    parser.add_argument("--enforce", action="store_true", help="Exit 1 when any gate fails")
    args = parser.parse_args()
    inputs = [args.suite, args.baseline, args.candidate]
    try:
        require(args.out.resolve() not in {p.resolve() for p in inputs}, "Output overlaps input")
        report = compare(*(json.loads(p.read_bytes()) for p in inputs))
        args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8")
    except (ValueError, KeyError, TypeError, OSError, OverflowError) as exc:
        parser.error(str(exc))
    print(report["decision"], "|", args.out)
    for g in report["gates"]:
        print("PASS" if g["passed"] else "FAIL", g["name"], f"{g['actual']:.5g}", g["op"], g["limit"])
    return int(args.enforce and report["decision"] == "HOLD")


if __name__ == "__main__":
    sys.exit(main())
