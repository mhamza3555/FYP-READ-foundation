from datetime import date
import unittest
from unittest.mock import patch
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from import_data import PRE, POST, MAX
from services.dashboard import dashboard, router, require_user

records = [
    {"_batch": 1, "District": "North", "Province/State": "A", PRE: 1, POST: 3, MAX: 4,
     "Day 1 Attendance": "Present", "Day 2 Attendance": "Late", "Day 3 Attendance": "Absent",
     "verified_link": {"participant_id": "private", "session_id": "s"}},
    {"_batch": 2, "District": "South", "Province/State": "B", PRE: 60, POST: 50, MAX: 100,
     "Day 1 Attendance": "Present", "Day 2 Attendance": "Leave", "Day 3 Attendance": "present"},
]
links = {(1, "private", "s"): {"pre": 2, "post": 3, "max": 4, "date": date(2026, 1, 1),
                               "trainers": {"a": "One", "b": "Two"}}}


class DashboardTest(unittest.TestCase):
    def test_summary(self):
        result = dashboard(records, links)
        overall = result["overall"]
        self.assertEqual(overall["gain"], 7.5)
        self.assertEqual(overall["count"], 2)
        self.assertEqual(overall["linked"], 1)
        self.assertEqual(overall["attendance"], 50)
        self.assertEqual(overall["days"][1]["leave"], 1)
        self.assertNotIn("private", str(result))

    def test_filters(self):
        for filters in [dict(region="A"), dict(district="North"), dict(trainer="b"),
                        dict(start=date(2026, 1, 1), end=date(2026, 1, 1))]:
            self.assertEqual(dashboard(records, links, **filters)["overall"]["gain"], 25)
        self.assertIsNone(dashboard(records, links, trainer="missing")["overall"])
        with self.assertRaises(HTTPException):
            dashboard(records, links, start=date(2026, 2, 1), end=date(2026, 1, 1))

    def test_permissions(self):
        app = FastAPI()
        app.include_router(router)
        client = TestClient(app)
        url = "/api/read-foundation/dashboard"
        self.assertEqual(client.get(url).status_code, 401)
        app.dependency_overrides[require_user] = lambda: {"role": "viewer"}
        with patch("services.dashboard.report_for", return_value=dashboard(records, links, district="North")):
            response = client.get(url + "?district=North")
            self.assertEqual(response.headers["cache-control"], "no-store")
            self.assertEqual(response.json()["overall"]["count"], 1)
            self.assertNotIn("private", response.text)

    def test_variable_attendance(self):
        sample = [dict(records[0],marks="PPP"),dict(records[1],marks="PPAPA")]
        overall = dashboard(sample,links)["overall"]
        self.assertEqual(overall["attendance"],75)
        self.assertEqual(overall["days"][4]["absent"],1)
        self.assertEqual(overall["days"][3]["present"],1)


class AggregateTest(unittest.TestCase):
    def test_day_counts_and_outcomes(self):
        from services.dashboard import aggregate
        from types import SimpleNamespace as Row
        rows = [Row(n=2, pre=100, post=120, gain=20, attendance="PA",
                    improved=1, unchanged=1, decreased=0),
                Row(n=1, pre=70, post=60, gain=-10, attendance="PPP",
                    improved=0, unchanged=0, decreased=1)]
        result = aggregate(rows)
        self.assertEqual(result["attendance"], 71.43)
        self.assertEqual(result["gain"], 3.33)
        self.assertEqual(result["days"][2]["present"], 1)
        self.assertEqual(result["count"], 3)
        self.assertIsNone(aggregate([]))
