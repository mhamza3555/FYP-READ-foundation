# Active source: AJK daily workshop simulation

Only AJK_All_14_Attendance.zip drives the operational pages. The archive declares
simulated records and generated daily attendance. Keep it outside Git.
In the backend environment with the local PostgreSQL database configured and
the original account tables initialized, run:

    python import_ajk.py "path/to/AJK_All_14_Attendance.zip"

Run once, then restart the backend. The importer requires permission to create
a schema and refuses to overwrite ajk. Old public and simulation datasets are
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
rank all three specialists using historical scores, independent of the model.
See private data/ajk/metrics.json for held-out error and baseline.
