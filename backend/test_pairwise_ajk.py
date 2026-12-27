import unittest
import pandas as pd
from pairwise_ajk import COLS, pairs, metrics


class PairwiseTests(unittest.TestCase):
    def test_subject_time_ties_and_direction(self):
        rows = pd.DataFrame({c:[0,1,2,3,4,5] for c in COLS})
        rows["cut"] = [1,1,2,2,1,1]
        rows["subject"] = ["A","A","A","A","B","B"]
        rows["observed"] = [1,3,2,2,4,2]
        diffs, labels = pairs(rows)
        self.assertEqual(len(diffs),4)
        self.assertTrue((abs(diffs)==1).all())
        self.assertEqual(labels.tolist(),[False,True,True,False])
        self.assertNotIn("observed",COLS)

    def test_order_and_membership(self):
        rows = pd.DataFrame(dict(subject=[i//10 for i in range(140)],
                                 sessions=5, observed=list(range(10))*14))
        self.assertEqual(metrics(rows,rows.observed)["hits"],70)
        self.assertEqual(metrics(rows,-rows.observed)["ndcg_at_5"],0)
