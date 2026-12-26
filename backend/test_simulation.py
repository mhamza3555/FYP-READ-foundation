"""Run with a disposable PostgreSQL database only, as described in MODULE_1.md."""
import csv
import io
import os
import unittest
import zipfile
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from services import bulk_import as bulk


def sample(comment="Clear"):
    data = dict.fromkeys(bulk.FIELDS, "sample")
    data.update(Training_Date="2025-01-01", Training_End_Date="2025-01-02",
                Duration_Days="2", Days_Attended="2", Attendance_Rate_Percent="100",
                Rating_Out_of_5="4", Pre_Training_Score_Percent="50",
                Post_Training_Score_Percent="75", Participant_Feedback=comment)
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=bulk.FIELDS)
    writer.writeheader()
    writer.writerow(data)
    return out.getvalue().encode()


class Simulations(unittest.TestCase):
    def test_parser(self):
        self.assertEqual(len(bulk.parse(sample(), False)[0]), 39)
        with self.assertRaises(bulk.Invalid):
            bulk.parse(b"invalid", False)
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as z:
            for name in ["a.csv", "b.csv"]:
                z.writestr(name, sample())
        self.assertEqual(len(list(bulk.sources(archive, "workshops.zip"))), 1)

    def test_access(self):
        app = FastAPI()
        app.include_router(bulk.router)
        client = TestClient(app)
        self.assertEqual(client.get("/api/imports/simulation").status_code, 401)
        self.assertEqual(client.post("/api/imports/simulation",
                         files={"file": ("a.csv", sample())}).status_code, 403)

    @unittest.skipUnless(os.getenv("RUN_SIM_TEST") == "1" and
                         bulk.engine.url.host == "127.0.0.1" and
                         bulk.engine.url.database == "sim_test", "requires local sim_test")
    def test_resume(self):
        app = FastAPI()
        app.include_router(bulk.router)
        app.dependency_overrides[bulk.admin_writer] = lambda: {"user_id": 1}
        app.dependency_overrides[bulk.require_trusted_origin] = lambda: None
        client = TestClient(app)

        def submit(raw, apply=True):
            import json
            response = client.post("/api/imports/simulation", files={"file": ("a.csv", raw)},
                                   data={"apply": str(apply), "confirmed": "true"})
            return json.loads(response.text.splitlines()[-1])

        with patch.object(bulk, "check_admin_session"):
            self.assertEqual(submit(sample(), False)["added"], 0)
            self.assertTrue(submit(sample())["complete"])
            self.assertEqual(submit(sample())["skipped"], 1)
            self.assertEqual(submit(sample()+sample().splitlines(True)[1])["added"], 0)
            self.assertIn("error", submit(sample("Changed")))
            self.assertEqual(bulk.summary()["feedback"], 1)

