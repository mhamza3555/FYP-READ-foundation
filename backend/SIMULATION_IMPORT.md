# Simulated workshop imports

Sign in as an administrator and open Dataset Management → Simulated workshop data.
Select a UTF-8 workshop CSV or one regional ZIP at a time. Validate it, check
the row count, confirm permission and select Import or resume. Keep the page open.
The administrator needs a database role able to create the simulation schema and
its tables on first import. Check the provider's storage allowance before importing.

The importer accepts the 39 feedback columns in FIELDS in services/bulk_import.py
in any order. It retains their values in simulation.feedback, including IDs,
dates, comments, roles, scores and themes. Reference lists, derived summaries,
HTML and README files are excluded. Repeated CSVs within nested ZIPs are counted
once. Limits are 128 MiB upload, 1 GiB expanded, 15,000 entries, three ZIP levels
including the outer file, and 20,000 feedback records per CSV.

Validation checks file structure and selected values without writing. Import
checks ID conflicts and session consistency in PostgreSQL. Each chunk commits
independently, typically around 8,000 rows. On interruption, reselect and validate
the same file, then resume. The server reads the uploaded bytes again but skips
completed files by SHA-256. Identical feedback IDs with identical fields do not
create new rows. Conflicting IDs stop the affected chunk for manual review.
The file ledger stores counts, actor ID and import time. Stopping a request can
allow a running chunk to finish.

Inspect simulation.sessions, simulation.session_trainers, simulation.enrollments
and simulation.feedback in the database. The assessment and attendance views
use one row per enrollment, regardless of trainer count. The participant and
trainer views list identifiers from imported workshops. The supplied data gives
attendance totals, not daily presence. No daily records are inferred.

The simulation schema is separate from public and does not feed operational
dashboards. Existing converted Excel batches remain in public staging. Operational
participant feedback reports include the original baseline and approved linked
imports only. Do not approve converted simulation batches as real records.
Import the original ZIPs to preserve every feedback field in simulation.
IDs are deduplicated within simulation, not across the two schemas.

Run python -m unittest test_simulation with the HTTPX test dependency installed.
For the write test use an empty disposable local database named sim_test at
127.0.0.1 with RUN_SIM_TEST=1 and DATABASE_URL set for that database.
