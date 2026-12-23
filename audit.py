"""Offline trend and optional human vs. judge audits of evaluation artifacts."""
import argparse
import json
import sys
from pathlib import Path
from statistics import mean

from evaluate import require, string


def trend(reports):
    require(len(reports) >= 2, "Supply two or more reports in chronological order")
    prior = None
    history = []
    for r in reports:
        require(r["schema"] == 1 and r["fingerprints"]["suite"] == reports[0]["fingerprints"]["suite"],
                "Cannot compare different suites or schemas")
        metrics = r["candidate"]
        item = dict(version=r["versions"][1], candidate=r["fingerprints"]["candidate"],
                    decision=r["decision"], grounded=metrics["grounded"],
                    p95_ms=metrics["p95_ms"], mean_usd=metrics["mean_usd"],
                    held_by=[g["name"] for g in r["gates"] if not g["passed"]])
        if prior:
            item["grounded_change_pp"] = round((item["grounded"] - prior["grounded"]) * 100, 4)
            item["p95_change_ms"] = item["p95_ms"] - prior["p95_ms"]
            item["cost_change_usd"] = round(item["mean_usd"] - prior["mean_usd"], 8)
        history.append(item)
        prior = item
    return history


def agreement(review, judge):
    """Compare explicit human votes with saved judge scores, never the release decision."""
    report = review["report"]
    require(report["fingerprints"] == judge["fingerprints"], "Different report inputs")
    require(string(judge["model"]) and string(judge["rubric"]), "Identify judge and rubric")
    expected = {(c["id"], s["repeat"]): s["grounded"]
                for c in report["cases"] for s in c["candidate"]}

    def keyed(items):
        entries = {}
        for row in items:
            key = row["case"], row["repeat"]
            require(type(key[1]) is int and key in expected and key not in entries, "Unknown or duplicate rating")
            entries[key] = row
        return entries

    human = keyed(review["notes"])
    ratings = keyed(judge["ratings"])
    require(all(type(j["pass"]) is bool for j in ratings.values()), "Judge pass must be boolean")
    results = []
    for key, note in human.items():
        vote = note["vote"]
        if vote == "Needs investigation" or key not in ratings:
            continue
        require(vote in ("Agree with score", "Dispute score"), "Unknown vote")
        label = expected[key] if vote == "Agree with score" else not expected[key]
        results.append(dict(case=key[0], repeat=key[1], human_pass=label,
                            judge_pass=ratings[key]["pass"], agree=label == ratings[key]["pass"]))
    return dict(model=judge["model"], rubric=judge["rubric"], total=len(expected), paired=len(results),
                agreement=mean(r["agree"] for r in results) if results else None, comparisons=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("trend", "agreement"))
    parser.add_argument("files", nargs="+", type=Path)
    options = parser.parse_args()
    try:
        files = [json.loads(p.read_bytes()) for p in options.files]
        result = trend(files) if options.mode == "trend" else agreement(*files)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, KeyError, TypeError, OSError, IndexError) as exc:
        sys.exit(f"Audit failed: {exc}")
