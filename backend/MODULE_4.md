# Module 4 • Learning gain

Open Analytics and scroll to Learning gain breakdown. Regions use participant province or state. Administrators can look up each assessment by district, batch reference, participant code or session and filter by outcome. A batch reference identifies a score pair, not a person across multiple trainings.

Raw gain equals post-test marks minus pre-test marks. The report also divides this difference by the maximum and multiplies by 100 for comparable percentage points. Group means weight each assessment once. Pre and post columns show mean percentages. Counts refer to assessments, so one participant can contribute multiple sessions.

The verified delivery views use Module 1's enrollment, score, session and trainer tables. The original READ baseline remains available for regional and individual reporting while awaiting a register. Confirmed rows replace the corresponding staged score in the report. Separate feedback records and trainer historical averages do not supply assessment scores.

The initial comparison rule uses the overall linked mean as a benchmark. Sessions with fewer than three scored enrollments are marked as small. Each trainer needs three eligible sessions and at least 75% above or below the benchmark for a consistent label. A shared session counts once overall and once in each assigned trainer's history. These descriptive comparisons help prioritize review of topic, baseline scores and attendance. They do not establish causation.

GET /api/read-foundation/learning-gain/report requires a valid session. Only administrators receive individual scores and participant codes. The Refresh button reloads the breakdown after confirmed assignments are saved in Dataset Management.
