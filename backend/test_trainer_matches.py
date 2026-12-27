import unittest
from fastapi import HTTPException
from services.trainer_matches import Criteria, rank


def profile(i, gain=15, rating=4):
    return dict(Trainer_ID=str(i), Trainer_Name="Example",
                Primary_Specialization="Math", Secondary_Specialization="Science",
                Region="North", District="A", Training_Sessions_Delivered=8,
                Average_Pre_Post_Gain_Percentage_Points=gain,
                Average_Feedback_Rating_Out_of_5=rating,
                Average_Attendance_Rate_Percent=90)


class RankingTests(unittest.TestCase):
    def test_priority_changes_order(self):
        rows = [profile(1, 27, 3), profile(2, 15, 5)]
        for priority, winner in (("Feedback", "2"), ("Learning gain", "1")):
            result = rank(rows, Criteria(subject="Science", priority=priority))
            self.assertEqual(result["matches"][0]["id"], winner)
            self.assertEqual(result["matches"][0]["points"]["Expertise"], 30)

    def test_no_padding_or_unrelated_local_matches(self):
        rows = [profile(1), profile(2, None), profile(3)]
        rows[0]["District"] = "B"
        rows[2]["Primary_Specialization"] = "Art"
        result = rank(rows, Criteria(subject="Math", region="North", district="A"))
        self.assertEqual(result["excluded"], 1)
        self.assertEqual([x["id"] for x in result["matches"]], ["1"])
        self.assertEqual(result["matches"][0]["points"]["Location"], 5)

    def test_limit_and_ties(self):
        results = rank([profile(i) for i in reversed(range(8))], Criteria(subject="Math"))
        self.assertEqual([x["id"] for x in results["matches"]], list("01234"))

    def test_invalid_or_incomplete(self):
        for subject, code in (("Unknown", 400), ("Math", 422)):
            with self.assertRaises(HTTPException) as e:
                rank([profile(1, None)], Criteria(subject=subject))
            self.assertEqual(e.exception.status_code, code)

    def test_forecast_uses_all_candidates_in_subject(self):
        rows = [profile(i) for i in range(11)]
        rows[-1]["Primary_Specialization"] = "Art"
        model = dict(model="Ridge",ratings={str(i):1+i/3 for i in range(11)})
        result = rank(rows, Criteria(subject="Math"), model)
        self.assertEqual([r["id"] for r in result["predicted"]], list("98765"))
        self.assertEqual([r["id"] for r in result["matches"]], list("01234"))
        self.assertEqual(rank(rows, Criteria(subject="Math"))["predicted"], [])
