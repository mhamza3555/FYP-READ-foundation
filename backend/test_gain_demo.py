import unittest

from fastapi import HTTPException
from pydantic import ValidationError

from services.gain_demo import Assessment, estimate, overview


class GainTests(unittest.TestCase):
    def test_supported_ranges_and_metrics(self):
        info = overview()
        self.assertEqual(len(info["tracks"]), 6)
        self.assertEqual(sum(row["count"] for row in info["tracks"]), 747)
        self.assertAlmostEqual(info["metrics"]["mae"], 7.951434, places=5)
        for row in info["tracks"]:
            for score in (row["low"], 60, row["high"]):
                result = estimate(Assessment(track=row["name"], pre=score))
                self.assertTrue(result["research_only"])
                self.assertAlmostEqual(result["gain"] + score, result["post"], places=2)
                self.assertTrue(0 <= result["post"] <= 100)

    def test_invalid_scores(self):
        for value in (float("nan"), float("inf"), True, -1, 101, "60"):
            with self.assertRaises(ValidationError):
                Assessment(track="Biology", pre=value)
        with self.assertRaises(ValidationError):
            Assessment(track="Biology", pre=60, post=99)

    def test_no_extrapolation(self):
        for track, pre in [("Unknown",60), ("Biology",21), ("Physics",67)]:
            with self.assertRaises(HTTPException) as error:
                estimate(Assessment(track=track, pre=pre))
            self.assertEqual(error.exception.status_code, 422)
