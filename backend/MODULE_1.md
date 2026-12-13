# Module 1 • Data management and validation

## Import or review a batch

1. Sign in as an administrator and open **Dataset Management**. Check **Batch quality and session links** for an existing batch before uploading another file.
2. For new data, choose the source type, select a single .xlsx workbook and click **Validate Dataset**. Use the first worksheet, a single header row and literal values. Preserve identifiers as text. The limits are 5 MB, 10,000 rows of data and 100 columns. The exact headers for each source are listed in `import_data.py`.
3. Review the counts and the reported Excel row numbers. Correct errors and validate again. An authorized administrator can confirm storage and import valid data while assignments are pending.
4. Trainer master imports populate trainer profiles and historical metrics. Feedback and READ imports enter the review queue. The data model stores the explicit participant codes from feedback. READ imports omit names, national IDs, phone numbers, birth dates and email columns. Check any free text before uploading.
5. Check **Dataset Import History** for the batch and the outcome. The activity log records actions with the actor, batch when available, counts and time. Each successful import or link and its log entry commit together.

## Confirm a session

Download the register beside a batch. **Assignments** contains the source keys, **Trainers** lists master IDs and names, and **Instructions** describes the required fields. Use the underlying attendance register or other confirmed source to fill the green columns. Keep the original batch and row keys.

| Field | Meaning |
| --- | --- |
| Batch_ID and Source_Record_ID | The source row within a batch. The READ key combines district and serial number. |
| Participant_ID | A stable participant code. Keep the supplied feedback code. Use the same ID across sources only for a confirmed match. |
| Session_ID | The official training reference shared by everyone enrolled in that session. Resolve conflicts in source session labels before entry. |
| Session_Region, Session_District, Session_Subject | The training location and topic. A participant's teaching subject and home district can differ. |
| Trainer_IDs | One or more confirmed trainer master IDs separated by commas. Use the complete set for every participant in the session. |
| Start_Date and End_Date | Optional confirmed session dates, using Excel dates or YYYY-MM-DD. |

Leave rows awaiting confirmation untouched. Select **Confirmed session links**, validate, confirm authorization and choose **Save links**. Each workbook covers one batch. Partial batches stay open. Downloading again returns only outstanding rows. A repeat of the same assignments is safe. A different mapping for a linked source, conflicting session details, an unknown trainer or a second assessment for one enrollment blocks the transaction.

A participant and session share one enrollment across the two source types. READ links store pre/post and maximum marks, three daily attendance entries, the comment and 16 feedback responses. Multi-trainer feedback stays at the session level unless the source identifies a single trainer. Raw source fields remain in staging alongside the verified link. The original CSV baseline stays in aggregate reporting. Later assessment rows join aggregate reporting after verification. Source-level feedback summaries can include unverified records.

## Suitability for modeling

The initial screen tests row format, target validity and variation, missing features, sample size and class balance. Each batch needs at least 30 complete rows, two varying input features and two distinct target values. A sentiment class needs at least 10% of complete rows. Neutral includes Neutral/Mixed. These are project defaults in `services/suitability.py` and should be evaluated for the intended model. Passing a screen does not establish predictive accuracy.

The screen uses average feedback rating for the trainer master, post-test minus pre-test marks for READ and the supplied sentiment label for feedback. For trainer-level modeling, every assessment or feedback row needs a verified link. Use `prepare_training_batch(conn, batch_id)` in downstream Python code to retrieve the screened feature and outcome columns. A failed screen raises ValueError with the outstanding issues.

## Administration and verification

- Run `python init_db.py` in the backend environment to create missing tables on a fresh PostgreSQL database. Set DATABASE_URL in the backend environment. Keep credentials outside version control. Create the first administrator with `python create_auth_user.py --username your_admin --role admin`.
- Configure AUTH_ALLOWED_ORIGINS with the browser origins used by the application. Set AUTH_COOKIE_SECURE=true for HTTPS deployments. The default development UI origin is http://localhost:5173.
- **Settings** supports account creation, role changes, deactivation, reactivation and password reset. Changing roles, account status or passwords revokes the affected account's sessions. Viewers have no access to imports, batch review or user management.
- Verify a release on a disposable database. Initialize twice, sign in with both roles, check that viewers cannot manage users or imports, and test session revocation. Validate and import one workbook per family, confirm a partial register, retry it, and check the remaining count. Verify a second assessment for the same enrollment is blocked. Compare enrollment, assessment and attendance totals with the accepted register.
- For the current production sources, the outstanding dependency is an authoritative mapping from each assessment or feedback row to its actual participant, training and trainer IDs. Until supplied, the source records remain available for review.
