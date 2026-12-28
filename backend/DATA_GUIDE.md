# Active source: AJK daily workshop simulation

AJK_All_14.zip uses the dashboard's TR- and WS- codes. It contains the same
simulated workshops, fictional profiles and generated daily attendance as
AJK_All_14_Expanded_Simulation.zip. Keep both archives outside Git.

For a fresh database, initialize the account tables, configure local PostgreSQL,
and run the following command from the backend directory.

    python import_ajk.py "path/to/AJK_All_14.zip"

Existing installations using the earlier expanded archive already show these
codes through the display mapping. Do not import a second copy on top of it.
Each archive has its own fingerprint. Train forecasts on the database you
actually use. Never copy a forecast file across archive versions.

When adding workshops via Excel, enter the code shown in Trainer Profiles for
an existing trainer. Use your own unique external IDs for new trainers and
workshops. Codes like TR-0001 and WS-0001 are reserved for the app.
The first successful Excel import stores the display mapping in ajk.display_ids.
Subsequent imports append numbers without renumbering existing records.

Restart the backend after importing. The importer requires permission to create
a schema and preserves the previous matching archive as ajk_before_expansion. Old public and simulation datasets are
unused by the dashboard. Authentication still uses existing accounts. No
legacy uploads are enabled in this archive-specific deployment.

In pgAdmin open read_fyp > Schemas > ajk > Tables. Trainers has one row per
specialist. Visits stores one attendance string per participant-workshop (P/A)
and paired scores. Feedback stores one evaluation per visit and trainer.
Source contains the archive fingerprint. Summary files are not extra visits.
Only fields needed by the app are imported. Keep the ZIP for original columns.

Run python train_ajk.py with xgboost, lightgbm and catboost installed alongside
the backend dependencies. All other training scripts are historical experiments.
The first 80 percent of workshop dates by ordered workshop count are used for
development, with ties at the cutoff assigned to test. The validation window
begins at the 64 percent mark. Train on completed histories only, excluding
workshops crossing boundaries and examples with fewer than two prior sessions.
The model predicts the next session rating using updated prior outcomes for
returning trainers. Assessments report observed pre/post differences. Recommendations
rank the top five of ten specialists using historical scores, independent of the model.
See private data/ajk/metrics.json for held-out error and baseline.


To build the expanded simulation locally with seed 42, run:

    python expand_ajk.py AJK_All_14_Attendance.zip AJK_All_14_Expanded_Simulation.zip

Each subject retains three original simulated profiles and gains seven SIM-
profiles with 20 lead workshops each. All participants added by the generator
are new and attend once. Their comments are templates. Do not use these for
independent NLP validation. The source and generated populations differ in
workshop format, experience distribution and number of sessions.

Tune three parameter values per model on validation MAE. Select by validation
only. For ranking, freeze all profiles at the time cutoff and compare their
top five with the five highest mean session ratings after the cutoff per
subject. Precision at five measures membership, not order. Location preferences
are excluded. These comparisons are simulator diagnostics only.

## Recommendation forecasts

Run train_ajk.py after importing the expanded archive. Each model family is
tuned by validation MAE. Select the family by validation precision at five,
breaking ties with validation MAE. Keep test scores for reporting only.
After evaluation, refit on all eligible completed sessions. Batch inference
writes private data/ajk/forecasts.json with the source digest. The API ranks
all subject candidates by these estimates in the predicted feedback view.
Missing forecasts, incomplete coverage or a changed digest disable that view.
Best match is still the default and never adds forecast points.

## Offline ranking comparison

Run python compare_rankers.py with the same dependencies. This compares
90-day average rating forecasts and subject-group ranking models. Windows
overlap within training. Each stacking fold sees only completed earlier
windows. Selection uses validation top-five membership with the first listed
model winning ties. The final comparison uses the same July 2025 cutoff
as prior experiments. The repeatedly inspected test period is exploratory.
No production predictions are overwritten. See data/ajk/ranking_comparison.json.

## Numerical pairwise experiment

Run python pairwise_ajk.py for the offline report in data/ajk/pairwise.json.
Pairs compare trainers in one subject at one forecast origin using later
90-day mean ratings. Model inputs contain only earlier numerical history.
The hybrid combines standardized expected wins, Ridge ratings and no-location
dashboard scores. Select by validation hits, breaking ties by binary NDCG@5.
Test relevance is membership in the five highest subsequent mean ratings.
The reused test period is exploratory. No production model or data changes.


## Trainer and workshop imports

Use the trainer template for summary profiles or the workshop template for individual evaluations. Use the same headers on every worksheet. Imported profiles receive separate codes. Best match can use their summary scores. Forecasts require workshop history. Once a profile has workshop evaluations, these replace its summary metrics in reports.

Administrators can download the workbook under Dataset Management. Use a single
file (.xlsx, .xls or UTF-8 .csv) with the supplied headers, values only, up to 10,000 evaluation rows
and 5 MB. Each file must hold complete new workshops. An existing session ID is
rejected. Repeat attendance and assessment results for co-trainers. Use separate
IDs for simulated and operational trainers. Uploads contribute to the same
aggregate reports. The source choice, digest, session IDs, actor and timestamp
are logged in ajk.excel_batches. The application role needs permission to create
this table on the first import. The original uploaded file is not retained.

Preview writes no records. Import revalidates and saves all rows in a single
transaction. The source digest then tracks the archive plus appended workbooks.
The new revision invalidates cached results and old predictions. After reviewing
new records run train_ajk.py to rebuild estimates. The original 10-per-subject
ranking benchmark is applicable only to complete 10-trainer groups.
