import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import pandas as pd
from train_feedback import examples, external


class HistoryTest(unittest.TestCase):
    def test_same_day_late_and_other_trainer_excluded(self):
        dates = pd.date_range("2025-01-01", periods=5)
        df = pd.DataFrame(dict(key=list("aaabaa"), day=dates[[0,1,2,2,3,4]],
                               available=dates[[0,1,3,2,3,4]], y=[2,4,5,1,1,3]))
        result = examples(df)
        self.assertEqual(result.count_prior.tolist(), [2,2,4])
        self.assertEqual(result.prior_rating.tolist(), [3,3,3])

    def test_conflicting_and_ambiguous_dates(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.csv"
            path.write_text("Training_Date,Session_ID,Trainer_Name,Rating_Out_of_5\n"
                            "01/02/2025,A,X,4\n13/02/2025,B,X,3\n02/14/2025,B,X,4\n"
                            "15-Feb-25,C,X,4\n15-Feb-25,C,X,5\n")
            self.assertEqual(external(path).y.tolist(), [4.5])
