import unittest
import pandas as pd
from train_profiles import CATS, NUM, FIELDS, TARGET, snapshots, split, expand_training


class ProfileTest(unittest.TestCase):
    def test_history_excludes_unavailable_and_current_ratings(self):
        d = pd.date_range("2025-01-01", periods=5)
        df = pd.DataFrame(dict(key="one", day=d, available=d[[0, 1, 3, 3, 4]],
                               subject="Math", region="North", gain=[5, 7, 25, 27, 30],
                               attendance=90, rating=[2, 4, 5, 1, 3]))
        domains = pd.DataFrame([["Science", "Math", "B.Ed.", "North", "A"]], columns=CATS)
        rows = snapshots(df, domains)
        self.assertEqual(rows[NUM[1]].tolist(), [2, 2, 4])
        self.assertEqual(rows[NUM[2]].tolist(), [6, 6, 16])
        self.assertEqual(rows[NUM[-1]].tolist(), [3, 3, 3])
        self.assertEqual(rows[TARGET].tolist(), [5, 1, 3])
        self.assertEqual(len(set(FIELDS)), 10)
        self.assertNotIn(TARGET, FIELDS)

    def test_group_isolation(self):
        df = pd.DataFrame({"group_id": list(range(84)) * 3})
        a, b, c = (set(t.group_id) for t in split(df))
        self.assertFalse(a & b or b & c or a & c)
        self.assertEqual(len(a | b | c), 84)

    def test_expansion_uses_prior_sessions_only(self):
        days = pd.date_range("2025-01-01", periods=20)
        raw = pd.DataFrame(dict(key="X", day=days, available=days, subject="Math",
                                region="North", gain=10, attendance=80, rating=3))
        domains = pd.DataFrame([["Science", "Math", "B.Ed.", "North", "A"],
                                ["Math", "Science", "B.Ed.", "South", "B"]], columns=CATS)
        block = snapshots(raw, domains)
        raw = pd.concat([raw, raw.iloc[-2:].assign(day=days[-2:] + pd.Timedelta(days=2),
                        available=days[-2:] + pd.Timedelta(days=2), rating=5)], ignore_index=True)
        train = snapshots(raw, domains)
        expanded = expand_training(train, domains, [("East", "C")])
        generated = expanded[expanded.group_id < 0]
        self.assertEqual(generated.group_id.nunique(), 6)
        self.assertEqual(set(generated.District), {"A", "B", "C"})
        self.assertTrue(generated.loc[generated[NUM[1]] == 18, NUM[-1]].eq(3).all())
        self.assertEqual(len(block), 18)
