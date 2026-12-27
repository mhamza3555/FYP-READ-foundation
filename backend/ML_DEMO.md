# Learning gain research demo

Sign in as a viewer or administrator. Open **Recommendations → Learning gain experiment**, select Biology, enter 60 and press **Predict gain**. Change the subject and repeat. Try 10 to demonstrate the range check. The form accepts only scores in each subject's observed range. It sends no name, trainer ID or final score.

## What the model learns

If a teacher starts at 60% and finishes at 78%, the training answer is +18 percentage points. During prediction the final score is unknown. We estimate the gain and add it to the starting score. A negative estimate means the predicted score fell. It does not establish harm caused by the training.

Ridge regression fits one shared slope for the standardized starting score and an offset per subject group. A penalty of 10 limits large coefficients. Each subject is encoded as its own indicator. The model has no teacher or trainer identifiers. It cannot distinguish two people with the same inputs or attribute outcomes to individual trainers.

## Evidence

The six assessment sheets supply 747 paired rows. We use the published pairs and have no independent identity check. Three summary rows were excluded. The two beliefs workbooks were excluded. Five validation folds keep identical combinations of subject and starting score together. Each fold learns its scaling and category encoding using training rows only. This measures performance within subject groups, not on new countries or necessarily new people.

| Method | Mean absolute error in percentage points |
| --- | ---: |
| Ridge | 7.95 |
| Subject mean post-test minus pre-test | 7.98 |
| CatBoost | 8.15 |
| LightGBM | 8.22 |
| XGBoost | 8.24 |
| Random Forest | 8.25 |

Ridge had the lowest error. Its advantage over the simple subject baseline was only 0.03 points. R² of 0.468 describes variation in gain, not classification accuracy. Gain already contains the pre-test score with a minus sign, so the post-score R² of 0.274 provides useful context. Average error is not a confidence interval.

The full demo uses all 747 Rwanda pairs. In a separate transfer test we trained a pre-test-only Ridge model on Rwanda because READ subject tracks differ. On 300 READ rows it missed by 10.33 points on average versus 7.97 for constant average gain. The result does not justify READ deployment. Future trainer prediction needs dated, reliably linked sessions, trainers and outcomes.

## Reproduce the demo

Source: Byukusenge, Pheneas and Nsengimana (2023), [Rwanda Quality Basic Education, Cohort II](https://doi.org/10.17632/g36zrks68z.1), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We derived paired scores, aggregate metrics and fitted coefficients from the Analysis 1 sheets.

The app uses services/gain_parameters.py offline. No raw workbooks are needed at runtime. The authenticated GET and POST endpoints share /api/ml/gain. The experiment makes no database writes to training records.

For local retraining put the version 1 archive and its Mendeley file listing in data/rwanda as download.zip and catalog.json. Run python train_gain.py in the backend environment. This rebuilds the Ridge validation metrics, the private paired_scores.csv and public aggregate parameters. Restart the API after retraining. The original five-model comparison results are in the local data/rwanda/results.csv. Keep source files private because raw worksheets include personal information.
