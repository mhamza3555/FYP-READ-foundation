import unittest
import pandas as pd
from compare_rankers import snapshot, X
from quality_rank import features, EXTRA


class SnapshotTest(unittest.TestCase):
    def test_late_feedback_and_future_ratings_do_not_enter_features(self):
        days = pd.date_range("2025-01-01",periods=5)
        frame = pd.DataFrame(dict(sid=list("abcd"),trainer="T",day=days[[0,1,2,3]],
                                  available=days[[0,1,3,4]],y=[3,4,1,5],
                                  responses=20,gain=10,attendance=.9))
        directory = pd.DataFrame({"subject":["Math"]},index=["T"])
        def build():
            return snapshot(frame,directory,days[3],days[-1]+pd.Timedelta(days=1))
        def enhanced():
            return features(frame.assign(rating_sd=.4),directory,days[3],days[-1]+pd.Timedelta(days=1))
        before = enhanced()
        a = build()
        self.assertEqual(a.loc["T","sessions"],2)
        self.assertEqual(a.loc["T","observed"],5)
        frame.loc[2:,"y"] = [5,1]
        b = build()
        pd.testing.assert_frame_equal(before[EXTRA], enhanced()[EXTRA])
        self.assertEqual(before.loc["T","peer_delta"],0)
        pd.testing.assert_frame_equal(a[X],b[X])
        self.assertEqual(b.loc["T","observed"],1)
