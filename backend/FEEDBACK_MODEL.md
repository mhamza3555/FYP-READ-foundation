# Next-session rating experiment

Run python train_feedback.py in the backend with the usual dependencies plus
xgboost, lightgbm and catboost, the simulation imports and the private READ
feedback CSV. Run python train_feedback.py --forecast 4.2 12 afterwards for
an illustrative forecast from a historical mean of 4.2 across 12 sessions.
Only load your own locally generated model. Keep the artifact private.

The target is one trainer's mean feedback rating for one session, on a 1–5 scale.
Features are the equally weighted mean of prior session ratings and log(1 + prior
sessions). At least two earlier sessions are required. Each forecast uses only
outcomes available before that session. Earlier test outcomes become available
for later forecasts, with model parameters frozen. This evaluates repeat trainers,
not unseen trainers or causal effectiveness. No current-session outcomes enter
its own forecast.

Select by validation MAE from April through August 2025, refit on synthetic
history through August, then test from September 2025. Sessions crossing a
boundary are excluded from the earlier block. Compare against previous mean
and a constant. Private evaluation.json records metrics. Rwanda assessments
have no trainer rating target and remain a separate gain experiment.

The READ probe groups by normalized name inside the feedback CSV only.
It excludes ambiguous, missing and conflicting session dates and assumes ratings
are available after the training day. The last roughly 30% of eligible dated
examples form the probe. Names are unverified proxies and cannot establish
identity in the trainer directory. This exploratory result cannot validate
a top-five ranking. Keep it outside the recommendation score until verified
trainer identifiers and dated outcomes support independent validation.
