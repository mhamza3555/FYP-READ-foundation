# Trainer profile experiment

From the backend environment run python train_profiles.py with the simulation
imports, private Trainer_Master_Dataset.csv and the dependencies in FEEDBACK_MODEL.md.
Outputs are private under data/profile_experiment. No web endpoint loads them.

The three split CSVs contain ten inputs and Next_Session_Feedback_Out_of_5.
Each example is one synthetic trainer at a session start. The target is the
mean of that trainer's session ratings. It measures feedback, not causal
effectiveness or ranking quality. Co-taught workshop outcomes may be shared.

- Sessions delivered, gain (post minus pre in percentage points), attendance
  and feedback use only completed, available prior sessions, equally weighted.
  At least two are required. During evaluation earlier outcomes can enter later
  histories. Each trainer belongs to just one split. Co-trainers may share events.
- Primary specialization and region use the first workshop as proxies.
- Secondary specialization, qualification, experience and district are simulated
  once per trainer with seed 42. Experience ranges from 1 to 15 years. Categories
  use the READ vocabulary, with unknown district where a region is absent.
  These assignments do not change targets. Do not interpret their effects as
  evidence about real trainers. Names and IDs are excluded from input features.

Compare five regressors per feature set. Retain the original LightGBM and XGBoost families for comparison by validation MAE. Refit on training
plus validation and test on disjoint trainers. Compare with a prior-rating baseline.
The four-history model excludes all proxies and generated fields. Metrics include
READ range and vocabulary checks. read_estimates.csv uses Trainer_ID only as an
output key. READ averages are assumed comparable to prior-session means.
No subsequent ratings are provided for these profiles, so the estimates cannot
measure real-world accuracy. Check the private metrics before interpreting them.

## Regional training expansion

After splitting by trainer, keep validation and test fixed. Include each READ
district and each simulation source district once per READ primary subject.
These are hypothetical contexts. The first 50 training donors supply all the
outcomes. Additional scenarios reuse their histories and are not independent
trainers. For each scenario sample 20 distinct session days from one donor,
preserve ordering and recompute gain, attendance and rating means only from
earlier available sessions. Start after six prior sessions. Assign simulated
credentials, experience and location independently of performance. Where the
source has only one district for a region, use it for missing training labels.
The raw database and the READ directory are unchanged.

The test set contains no new regional evidence for Punjab, Khyber Pakhtunkhwa
or Islamabad. Coverage of their category labels cannot validate transfer.
