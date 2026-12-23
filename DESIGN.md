# Evaluation design and operating guide

## Decision boundary

This tool compares recorded outputs for short-answer retrieval tasks. A suite owner defines which answers and source IDs count as sufficient. A release engineer supplies two matched runs. A reviewer inspects failures and records disagreements. None of these roles needs a model key to reproduce a decision.

```mermaid
flowchart TD
  S["Reviewed cases and source catalog"] --> V["Validate case and repeat IDs"]
  B["Baseline traces"] --> V
  C["Candidate traces"] --> V
  V --> M["Score each response"]
  M --> R["Aggregate metrics and paired changes"]
  R --> G["Seven release checks"]
  G --> O["JSON report and exit code"]
  O --> D["Static review dashboard"]
  O --> T["Historical comparison"]
  D --> H["Export reviewer notes"]
  H --> A["Agreement audit"]
  J["Recorded judge ratings"] --> A
```

## Input contract

Generate the three sample JSON files with `python example.py` in a fresh working directory. The generator overwrites files with the sample names. Treat the generated files as examples, and give real exports distinct names.

The **suite** has a `sources` object mapping IDs to text and a `cases` array. A case looks like this.

```json
{
  "id": "deadline",
  "category": "Timing",
  "question": "How many days did removal take for A102?",
  "answers": ["7", "7 days"],
  "required": ["ticket", "review"],
  "critical": false
}
```

Empty `answers` and `required` together mean the system should abstain. Every answerable case must have a source. Record each critical designation before running the comparison. Choose explicit aliases for alternate valid wording.

Each **run** has a string `version` and an `observations` array. Use a different version identifier for each model, retrieval or prompt configuration. One observation looks like this.

```json
{
  "id": "deadline",
  "repeat": 1,
  "answer": "7",
  "retrieved": ["ticket", "review"],
  "citations": ["ticket", "review"],
  "latency_ms": 529,
  "cost_usd": 0.0025
}
```

Use JSON null for abstention. Preserve retrieval order. Repeat IDs are positive integers. Every case needs the same number of repeats, at least two, with matching IDs across runs. Duplicate case/repeat pairs, unknown retrieval IDs, negative or non-finite timing and cost values fail validation. Unknown citations are allowed as model output and scored as failures.

The report stores full source text, traces and SHA-256 fingerprints of the sorted-key JSON inputs. Input order in arrays affects fingerprints. Fingerprints help identify inputs but do not authenticate their origin.

## Scoring

| Metric | Unit and rule |
| --- | --- |
| Answer accuracy | Fraction of observations matching an accepted answer after case folding and whitespace normalization. Null is correct only on abstention cases. |
| Citation match | Fraction with exactly the required citation set and every citation in retrieval. A correct empty citation set can pass even when the answer fails. |
| Grounded pass rate | Fraction satisfying both checks for the same observation. |
| Retrieval recall at 3 | Average fraction of required sources among the first three retrieved IDs. Excludes abstention cases. |
| Correct abstention | Grounded pass rate on abstention cases. The response must be null with no citations. |
| Repeat stability | Fraction of cases with the same normalized answer and citation set on every repeat. Two valid aliases may be unstable. Repeated errors can be stable. |
| P95 latency | Nearest rank over observations. With 24 samples this is the 23rd smallest time. |
| Mean cost | Arithmetic mean of supplied USD costs per observation. |
| Critical failures | Count of critical cases with at least one failed grounded check. |

A case passes only when every repeat passes. A regression goes from pass to fail, and a fix goes from fail to pass. A case failing in both versions is still failing, even if one repeat improved. Inspect individual repeats to understand changes hidden by the label.

The release policy in [evaluate.py](evaluate.py) requires zero critical failures, at least 90% accuracy, 90% grounded passes and 95% stability. Grounded performance cannot decline. P95 must be at most 800 ms and mean cost at most $0.003. Equality passes. These are illustrative thresholds. Set them against a representative baseline, business impact and service objectives before applying them elsewhere.

## Review and monitoring

Generate a second report to illustrate the trend command.

```bash
python evaluate.py cases.json baseline.json baseline.json --out initial.json
python audit.py trend initial.json report.json
```

Supply reports oldest first. The audit rejects changes to the suite fingerprint. It shows successive changes in grounded percentage points, latency and cost. It does not infer statistical significance or collect production traffic. Ensure the policy, traffic mix, cost basis and repeat design are comparable.

For an optional agreement check, save a note in **Human review** and export the review as `review.json`. Supply ratings from an independent external judge using the same binary grounded-pass rubric. The following example illustrates the format. Replace the empty fingerprints object with the complete `report.fingerprints` object from the export.

```json
{
  "model": "example-judge-version",
  "rubric": "grounded-pass-v1",
  "fingerprints": {},
  "ratings": [{"case": "deadline", "repeat": 1, "pass": false}]
}
```

Run `python audit.py agreement review.json judge.json`. Agree means the reviewer accepts the candidate's binary score. Dispute reverses it. Unresolved notes and unmatched ratings are excluded. Agreement is null when no pair exists. Review the paired count alongside the result. The framework never invokes a judge or lets a vote change a gate.

## Engineering choices and limits

- **Recorded traces** separate scoring from inference and let reviewers reproduce a decision without network access. Collect comparable raw timings and prices upstream.
- **Strict source sets** catch missing and fabricated citations. They cannot establish semantic entailment, detect all hallucinations or recognize an equally valid alternative source set.
- **A static browser app** keeps local reports in the tab and exports reviewer notes manually. It displays the supplied report and trusts its scores. Use the Python evaluator for an authoritative recomputation. Keep confidential traces out of public deployments.
- **CI** verifies that a passing control exits 0 and a deliberately failing fixture exits 1. A successful workflow means the evaluator behaved correctly. To gate an actual release, run the evaluator on your own inputs with `--enforce` and propagate its exit code before deployment.
- **Safety coverage** is limited to the synthetic untrusted memo and abstention examples. Broader red-team testing, independent human annotation, live inference and production monitoring infrastructure are outside this example.
