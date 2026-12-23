import unittest

from audit import agreement, trend
from evaluate import compare
from example import fixture, trace


class Audit(unittest.TestCase):
    def setUp(self):
        self.report = compare(fixture(), trace(), trace(True))
        self.review = dict(report=self.report, notes=[
            dict(case="deadline", repeat=1, vote="Agree with score")])
        self.judge = dict(fingerprints=self.report["fingerprints"], model="simulated",
                          rubric="v1", ratings=[{"case":"deadline", "repeat":1, "pass":False}])

    def test_change(self):
        first = compare(fixture(), trace(), trace())
        self.assertEqual(trend([first, self.report])[1]["grounded_change_pp"], -12.5)

    def test_suite_mismatch(self):
        other = fixture()
        other["cases"][0]["question"] += " Revised"
        with self.assertRaises(ValueError):
            trend([self.report, compare(other, trace(), trace())])

    def test_agreement_and_dispute(self):
        self.assertEqual(agreement(self.review, self.judge)["agreement"], 1)
        self.review["notes"][0]["vote"] = "Dispute score"
        self.assertEqual(agreement(self.review, self.judge)["agreement"], 0)

    def test_no_ratings_is_not_perfect_agreement(self):
        self.review["notes"][0]["vote"] = "Needs investigation"
        self.assertIsNone(agreement(self.review, self.judge)["agreement"])

    def test_judge_mismatch(self):
        self.judge["fingerprints"] = {}
        with self.assertRaises(ValueError):
            agreement(self.review, self.judge)
