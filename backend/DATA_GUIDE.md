# READ data guide

The app reads PostgreSQL. Private source files in backend/data are for import and research.

| Source | Purpose |
| --- | --- |
| Trainer_Master_Dataset.csv | Trainer directory and recommendation inputs |
| Participant_Training_Feedback_Dataset.csv | Feedback summaries and identity review |
| read_foundation/read_foundation_master.csv | District assessments, attendance and feedback |
| PostgreSQL simulation schema | Synthetic AJK and Gilgit workshop histories for offline training |
| profile_experiment | Generated splits, models, metrics and experimental estimates |

The three READ sources describe different records. Do not join them by name.
The dashboard uses verified links for session attribution. Estimates do not set rankings.
Skip the supplemental schema for app-only transfers. It contains redundant district
copies and unrelated samples. Keep simulation separate from operational tables.

For older research only, restore data/rwanda from private storage before retraining
the Rwanda experiment. Its API uses bundled model parameters. Restore
data/feedback_experiment or rerun train_feedback.py before using the older
two-feature forecast CLI. Neither folder is needed to run the dashboard.
