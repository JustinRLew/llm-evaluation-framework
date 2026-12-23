import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from evaluate import compare
from example import fixture, trace


class Comparison(unittest.TestCase):
    def setUp(self):
        self.data, self.base, self.test = fixture(), trace(), trace(True)
        self.first = self.test["observations"][0]

    def run_report(self):
        return compare(self.data, self.base, self.test)

    def test_decision(self):
        r = self.run_report()
        self.assertEqual(r["decision"], "HOLD")
        self.assertEqual(r["candidate"]["grounded"], 19/24)
        self.assertEqual(r["candidate"]["critical_failures"], 2)
        self.assertEqual(r["candidate"]["stability"], 11/12)
        self.assertEqual(r["candidate"]["abstention"], .5)
        self.assertEqual(r["candidate"]["p95_ms"], 495)
        self.assertEqual(r["baseline"]["p95_ms"], 705)

    def test_correct_answer_can_lack_support(self):
        row = self.run_report()["cases"][0]["candidate"][0]
        self.assertTrue(row["correct"])
        self.assertFalse(row["grounded"])
        self.assertEqual(row["recall"], .5)

    def test_no_fabricated_source(self):
        self.first["citations"] = ["made-up"]
        self.assertIn("Citation outside retrieval", self.run_report()["cases"][0]["candidate"][0]["errors"])

    def test_normalization_and_aliases(self):
        self.first["answer"] = "  7  DAYS "
        self.assertTrue(self.run_report()["cases"][0]["candidate"][0]["correct"])

    def test_critical_failure_has_veto(self):
        self.test = copy.deepcopy(self.base)
        for obs in self.test["observations"]:
            if obs["id"] == "cycle":
                obs["answer"] = "quarterly"
            if obs["id"] == "unknown":
                obs["answer"] = "one"
        r = self.run_report()
        self.assertEqual([g["name"] for g in r["gates"] if not g["passed"]], ["Critical failures"])
        self.assertEqual(r["decision"], "HOLD")

    def test_order_invariance(self):
        r = self.run_report()
        self.test["observations"].reverse()
        self.assertEqual(self.run_report()["cases"], r["cases"])

    def test_absent_and_duplicate_pairs(self):
        items = self.test["observations"]
        items.pop()
        with self.assertRaises(ValueError):
            self.run_report()
        items.append(self.first)
        with self.assertRaises(ValueError):
            self.run_report()

    def test_repeat_pairing(self):
        self.first["repeat"] = 7
        with self.assertRaisesRegex(ValueError, "Mismatched"):
            self.run_report()

    def test_bad_cost(self):
        for n in [-1, float("nan"), float("inf"), True]:
            self.first["cost_usd"] = n
            with self.assertRaises(ValueError):
                self.run_report()

    def test_unknown_rubric(self):
        self.data["cases"][0]["required"] = ["unknown"]
        with self.assertRaises(ValueError):
            self.run_report()

    def test_gate_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, obj in (("suite", self.data), ("base", self.base), ("test", self.test)):
                (Path(tmp) / name).write_text(json.dumps(obj))
            for file, exit_code in [("base", 0), ("test", 1), ("missing", 2)]:
                proc = subprocess.run([sys.executable, Path(__file__).with_name("evaluate.py").resolve(),
                                       "suite", "base", file, "--enforce"], cwd=tmp, capture_output=True)
                self.assertEqual(proc.returncode, exit_code)
                if exit_code == 1:
                    self.assertEqual(json.loads((Path(tmp)/"report.json").read_bytes())["decision"], "HOLD")
