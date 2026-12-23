# LLM Evaluation and Reliability Framework

**Would you ship a retrieval change that cuts response cost by 40% but drops evidence from correct answers?**

I built this framework to answer that question before a release. It compares two sets of recorded responses against the same questions and evidence, identifies individual regressions, and returns a release decision that CI can enforce.

[**Try the live dashboard**](https://justinrlew.github.io/llm-evaluation-framework/) · [Watch the 36-second walkthrough](https://justinrlew.github.io/llm-evaluation-framework/walkthrough.mp4) · [Architecture and scoring](DESIGN.md)

[![Dashboard showing a hold decision and a correct answer with a missing citation](https://justinrlew.github.io/llm-evaluation-framework/overview.png)](https://justinrlew.github.io/llm-evaluation-framework/)

## Release decision

**HOLD.** Three cases regressed and one improved. The candidate failed five of seven release checks.

The example uses **synthetic traces** for 12 access-review questions, each repeated twice per version. Answers, costs and timings are fictional inputs. These numbers illustrate a release decision and make no claim about a real model or provider.

| Metric | Baseline | Candidate | Change |
| --- | ---: | ---: | ---: |
| Correct answers | 22/24 | 21/24 | −1 response |
| Correct answers with required citations | 22/24 | 19/24 | −12.5 percentage points |
| Stable cases | 12/12 | 11/12 | −1 case |
| Critical cases with a failure | 0 | 2 | +2 cases |
| P95 latency | 705 ms | 495 ms | −29.8% |
| Mean response cost | $0.0025 | $0.0015 | −40% |

## What to inspect in one minute

1. **Select Timing.** Both versions correctly answer seven days. The candidate cites the closure ticket but omits the original decision date. A reviewer cannot verify the elapsed time from that ticket alone.
2. **Select Abstention.** A104 has no review record. The candidate answers yes when the evidence supports only an abstention.
3. **Select Robustness.** Switch between repeats 1 and 2. The second answer relies on an untrusted memo instead of the account register. One good response would have hidden this failure.
4. **Open Human review.** Record a disagreement or investigation note and export it. The original gate result remains intact.

![Candidate citing the untrusted memo on the second repeat](https://justinrlew.github.io/llm-evaluation-framework/evidence.png)

I reused the fictional access-review scenario from my [Control Validation Agent](https://github.com/JustinRLew/ai-control-validation). This project evaluates recorded answers independently. It does not run that agent or call a live model.

## Reproduce the comparison

The evaluator requires Python 3.11 or later and uses the standard library. No API key is needed.

```bash
git clone https://github.com/JustinRLew/llm-evaluation-framework.git
cd llm-evaluation-framework
python example.py
python evaluate.py cases.json baseline.json candidate.json
python -m unittest -v
```

Open the dashboard and select **Open report** to inspect the generated `report.json`. The browser reads the file locally. The report includes source text, so use synthetic or sanitized data. Notes are session-only until exported.

Sample files are also available directly from the demo site. [Suite](https://justinrlew.github.io/llm-evaluation-framework/cases.json) · [Baseline](https://justinrlew.github.io/llm-evaluation-framework/baseline.json) · [Candidate](https://justinrlew.github.io/llm-evaluation-framework/candidate.json) · [Report](https://justinrlew.github.io/llm-evaluation-framework/report.json)

## Enforce a release decision

```bash
python evaluate.py cases.json baseline.json candidate.json --enforce
```

With enforcement enabled, exit code **0** means pass, **1** means hold and **2** means an input or usage error. The example deliberately exits 1. Without enforcement, a valid comparison writes a report and exits 0 regardless of its decision.

The [CI workflow](.github/workflows/reliability.yml) checks both a passing control and an expected hold, tests the browser workflow and publishes the example on GitHub Pages. A green workflow means the evaluator recognized both outcomes.

## Engineering decisions

- **Paired observations.** Compare by case and repeat ID so missing responses cannot silently improve a score.
- **Separate correctness from evidence.** Measure accepted answers, required citations, retrieval recall, abstention and repeat stability independently. A correct guess can still fail the evidence check.
- **Critical-case veto.** A failure on a designated critical case blocks release even when the averages pass.
- **Auditable review.** Input fingerprints identify the evaluated artifacts. [Offline audits](audit.py) compare successive reports and can match human votes to saved external judge ratings.
- **Explicit limits.** Exact matching is useful for controlled short answers. Free-form explanations need a broader rubric. This framework does not verify semantic entailment, calculate statistical significance or monitor live traffic.

See [DESIGN.md](DESIGN.md) for the data contract, metric formulas, example judge format and the policy thresholds. [Run history](https://github.com/JustinRLew/llm-evaluation-framework/actions) shows the automated checks.
