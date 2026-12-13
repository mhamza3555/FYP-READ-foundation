# Module 7 · Web dashboard

Sign in to open Training overview. The sun and moon switch between charcoal and light themes. The default is dark. Appearance preferences are local to the browser and carry over between accounts using it. System reduced motion overrides animations. Use the page search to navigate. The bell checks for assessment rows awaiting verified assignment when opened. It does not send email.

Both roles have access to aggregate analytics, feedback, recommendations and the trainer directory. Administration, import review and individual assessment search require an administrator. Access control remains on the server.

## Dashboard report

GET `/api/read-foundation/dashboard` uses the same eligible READ records and verified scores as Module 4. It accepts optional region, district, trainer, start and end parameters. Region and district refer to the participant. Trainer IDs and inclusive ISO dates refer to verified deliveries. A training session with multiple trainers contributes one record per assessment. Applying a trainer or date constraint excludes records without a confirmed match. No register means no verified trainer choices.

Each assessment contributes once to mean pre-test and post-test percentages. Gain is the average change in percentage points. Other views explicitly labelled points show raw marks. Attendance is the percentage of day entries marked present, with a separate calculation including late arrivals.

Select a district bar or table name to narrow the report. Use the filter icon for additional criteria. Export report downloads the current selection as a CSV or opens the browser print dialog for PDF. The printable tables include every matching district across chart pages. The assessment breakdown exports group summaries only. Feedback and recommendation pages have separate CSV exports. Handle downloaded reports according to your organisation's data policy.

## Verification

Run `python -m pip install httpx` for the optional FastAPI test client dependency. From the configured backend environment run `python -m unittest test_dashboard -v`. It uses synthetic records and mocked reads. From the frontend run `npm run lint` and `npm run build`. Test both roles in an isolated browser with synthetic data before deploying.
