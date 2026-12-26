"""Resumable imports for simulated workshop exports only."""
import csv
import hashlib
import io
import json
import zipfile
from datetime import date
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from database.database import engine
from services.auth_service import admin_writer, check_admin_session, require_admin, require_trusted_origin

router = APIRouter(prefix="/api/imports/simulation")
FIELDS = """Feedback_ID Session_ID Subject Training_Topic Trainer_ID Trainer_Name
Training_Date Training_End_Date Duration_Days Delivery_Mode Participant_ID Region
Network District Area School_ID School_Name School_Level Teaching_Subject Target_Class
Teaching_Experience_Years Feedback_Date Rating_Out_of_5 Days_Attended Attendance_Rate_Percent
Pre_Training_Score_Percent Post_Training_Score_Percent Pre_Post_Gain_Percentage_Points
Participant_Feedback Language Sentiment_Label Trainer_Feedback Strength_Theme Improvement_Theme
Trainer_Role Trainer_Count Daily_Time_PKT Trainer_Delivery Participant_Session_ID""".split()
COLS = ",".join(k.lower() for k in FIELDS)
LIMIT = 128 * 1024**2
LOCK = 73704590
DDL = [
    "CREATE SCHEMA IF NOT EXISTS simulation",
    """CREATE TABLE IF NOT EXISTS simulation.files (
        digest text PRIMARY KEY, rows_count int NOT NULL, added int NOT NULL,
        actor int NOT NULL, imported_at timestamptz DEFAULT now())""",
    """CREATE TABLE IF NOT EXISTS simulation.sessions (
        session_id text PRIMARY KEY, subject text, training_date date, region text)""",
    """CREATE TABLE IF NOT EXISTS simulation.session_trainers (
        session_id text REFERENCES simulation.sessions, trainer_id text,
        PRIMARY KEY(session_id,trainer_id))""",
    """CREATE TABLE IF NOT EXISTS simulation.enrollments (
        participant_session_id text PRIMARY KEY, session_id text REFERENCES simulation.sessions,
        participant_id text, days_attended int, duration_days int, pre numeric, post numeric,
        UNIQUE(session_id, participant_id), UNIQUE(participant_session_id,session_id))""",
    "CREATE TABLE IF NOT EXISTS simulation.feedback (" +
    ",".join(k.lower()+" text NOT NULL" for k in FIELDS) + """,
        PRIMARY KEY(feedback_id), source_digest text REFERENCES simulation.files,
        FOREIGN KEY(session_id, trainer_id) REFERENCES simulation.session_trainers,
        FOREIGN KEY(participant_session_id, session_id)
        REFERENCES simulation.enrollments(participant_session_id,session_id))""",
    """CREATE OR REPLACE VIEW simulation.assessments AS
        SELECT participant_session_id, pre, post, post-pre AS gain FROM simulation.enrollments""",
    """CREATE OR REPLACE VIEW simulation.attendance AS
        SELECT participant_session_id, days_attended, duration_days FROM simulation.enrollments""",
    """CREATE OR REPLACE VIEW simulation.participants AS
        SELECT DISTINCT participant_id FROM simulation.enrollments""",
    """CREATE OR REPLACE VIEW simulation.trainers AS
        SELECT DISTINCT trainer_id, trainer_name FROM simulation.feedback""",
]


class Invalid(ValueError):
    pass


def sources(stream, name):
    remaining = 1024**3
    entries = 0
    seen = set()

    def walk(src, filename, depth):
        nonlocal remaining, entries
        if filename.lower().endswith(".csv"):
            data = src.read(LIMIT + 1)
            if len(data) > LIMIT:
                raise Invalid("CSV exceeds 128 MiB.")
            digest = hashlib.sha256(data).hexdigest()
            if digest not in seen:
                seen.add(digest)
                yield digest, data
            return
        if depth > 2:
            raise Invalid("Too many nested archives.")
        with zipfile.ZipFile(src) as archive:
            for item in archive.infolist():
                entries += 1
                if entries > 15000:
                    raise Invalid("Archive contains too many files.")
                if not item.filename.lower().endswith((".csv", ".zip")):
                    continue
                remaining -= item.file_size
                if remaining < 0 or item.file_size > LIMIT or item.flag_bits & 1:
                    raise Invalid("Encrypted or oversized archive entry.")
                yield from walk(io.BytesIO(archive.read(item)), item.filename, depth+1)
    yield from walk(stream, name, 0)


def parse(data, archive):
    reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    header = next(reader, [])
    if len(header) != len(FIELDS) or set(header) != set(FIELDS):
        if archive and "Feedback_ID" not in header and header[:1] in (
                ["Trainer_ID"], ["Subject"], ["Participant_ID"], ["Area"], ["Session_ID"]):
            return None
        raise Invalid("Expected a 39-column simulated feedback CSV.")
    order = [header.index(k) for k in FIELDS]
    rows = []
    for line, values in enumerate(reader, 2):
        if len(values) != len(header) or any("\x00" in x for x in values) or sum(map(len,values)) > 16000:
            raise Invalid(f"Malformed CSV record {line}.")
        r = tuple(values[i] for i in order)
        try:
            if any(not r[i].strip() or len(r[i]) > 200 for i in (0,1,2,4,10,11,38)):
                raise ValueError
            if not (date.fromisoformat(r[6]) <= date.fromisoformat(r[7])
                    and 0 <= int(r[23]) <= int(r[8]) <= 365 and int(r[8]) > 0
                    and 1 <= int(r[22]) <= 5
                    and all(0 <= float(r[i]) <= 100 and len(r[i]) <= 12 and "e" not in r[i].lower()
                            for i in (24,25,26))):
                raise ValueError
        except ValueError:
            raise Invalid(f"Invalid ID, date, rating, attendance or score at record {line}.") from None
        rows.append(r)
        if len(rows)>20000:
            raise Invalid("Split individual CSVs into files of 20,000 rows or fewer.")
    if not rows:
        raise Invalid("Empty feedback CSV.")
    return rows


def write_chunk(conn, files, user):
    q = conn.exec_driver_sql
    q(f"SELECT pg_advisory_xact_lock({LOCK})")
    check_admin_session(conn, user)
    done = set(q("SELECT digest FROM simulation.files WHERE digest=ANY(%s)", (list(files),)).scalars())
    if len(done)==len(files):
        return 0
    q("CREATE TEMP TABLE incoming (LIKE simulation.feedback) ON COMMIT DROP")
    with conn.connection.driver_connection.cursor() as cursor:
        with cursor.copy("COPY incoming ("+COLS+",source_digest) FROM STDIN") as cp:
            for key, rows in files.items():
                if key not in done:
                    for row in rows:
                        cp.write_row((*row,key))
    q("CREATE TEMP TABLE fresh ON COMMIT DROP AS SELECT DISTINCT ON (feedback_id) * FROM incoming ORDER BY feedback_id,source_digest")
    q("CREATE UNIQUE INDEX ON fresh(feedback_id)")
    for other in ("fresh", "simulation.feedback"):
        if q(f"""SELECT 1 FROM incoming i JOIN {other} f USING(feedback_id)
                 WHERE to_jsonb(i)-'source_digest' <> to_jsonb(f)-'source_digest' LIMIT 1""").first():
            raise Invalid("A feedback ID has conflicting values. Review the source before retrying.")
    q("DELETE FROM fresh USING simulation.feedback f WHERE f.feedback_id=fresh.feedback_id")
    q("""INSERT INTO simulation.sessions SELECT DISTINCT session_id,subject,training_date::date,region
        FROM fresh ON CONFLICT DO NOTHING""")
    q("""INSERT INTO simulation.session_trainers SELECT DISTINCT session_id, trainer_id FROM fresh
        ON CONFLICT DO NOTHING""")
    q("""INSERT INTO simulation.enrollments SELECT DISTINCT participant_session_id,session_id,
        participant_id,days_attended::int,duration_days::int,pre_training_score_percent::numeric,
        post_training_score_percent::numeric FROM fresh ON CONFLICT DO NOTHING""")
    if q("""SELECT 1 FROM fresh f JOIN simulation.sessions s USING(session_id)
        LEFT JOIN simulation.enrollments e USING(participant_session_id)
        WHERE e.participant_session_id IS NULL OR
        (s.subject,s.training_date,s.region,e.session_id,e.participant_id,e.days_attended,e.duration_days,e.pre,e.post)
        IS DISTINCT FROM (f.subject,f.training_date::date,f.region,f.session_id,f.participant_id,
        f.days_attended::int,f.duration_days::int,f.pre_training_score_percent::numeric,
        f.post_training_score_percent::numeric) LIMIT 1""").first():
        raise Invalid("Conflicting session or participant results. The affected chunk was rolled back.")
    q("""INSERT INTO simulation.files SELECT i.source_digest,i.n,coalesce(a.n,0),%s
        FROM (SELECT source_digest,count(*) n FROM incoming GROUP BY 1) i
        LEFT JOIN (SELECT source_digest,count(*) n FROM fresh GROUP BY 1) a USING(source_digest)""",
      (user["user_id"],))
    return q("INSERT INTO simulation.feedback SELECT * FROM fresh").rowcount


def run(stream, name, user, apply):
    known = set()
    with engine.begin() as conn:
        if apply:
            conn.exec_driver_sql(f"SELECT pg_advisory_xact_lock({LOCK})")
            check_admin_session(conn, user)
            for statement in DDL:
                conn.exec_driver_sql(statement)
        if conn.exec_driver_sql("SELECT to_regclass('simulation.files')").scalar():
            known.update(conn.exec_driver_sql("SELECT digest FROM simulation.files").scalars())
    stats = dict(files=0, rows=0, added=0, skipped=0, reference=0)
    pending = {}
    pending_bytes = 0
    size = 0
    def flush():
        if pending:
            with engine.begin() as conn:
                added = write_chunk(conn, pending, user)
            stats["added"] += added
            stats["skipped"] += sum(map(len,pending.values())) - added
            pending.clear()
    for key, data in sources(stream,name):
        rows = parse(data,name.lower().endswith(".zip"))
        if rows is None:
            stats["reference"] += 1
            continue
        stats["files"] += 1
        stats["rows"] += len(rows)
        if key in known:
            stats["skipped"] += len(rows)
        elif apply:
            pending[key] = rows
            size += len(rows)
            pending_bytes += len(data)
            if size >= 8000 or pending_bytes >= 12 * 1024**2:
                flush()
                size = 0
                pending_bytes = 0
        if stats["files"] % 50 == 0:
            yield dict(stats)
    if not stats["files"]:
        raise Invalid("No workshop feedback CSVs found.")
    flush()
    yield dict(stats, complete=True)


@router.get("", dependencies=[Depends(require_admin)])
def summary():
    with engine.connect() as c:
        if not c.exec_driver_sql("SELECT to_regclass('simulation.files')").scalar():
            return dict(files=0,feedback=0,sessions=0,enrollments=0)
        return dict(c.exec_driver_sql("""SELECT (SELECT count(*) FROM simulation.files) files,
          (SELECT count(*) FROM simulation.feedback) feedback,
          (SELECT count(*) FROM simulation.sessions) sessions,
          (SELECT count(*) FROM simulation.enrollments) enrollments""").mappings().one())


@router.post("", dependencies=[Depends(require_trusted_origin)])
def upload(file: UploadFile = File(...), apply: bool = Form(False),
           confirmed: bool = Form(False), user: dict = Depends(admin_writer)):
    name = file.filename or ""
    if not name.lower().endswith((".csv",".zip")) or not file.size or file.size > LIMIT:
        raise HTTPException(400, "Select a CSV or ZIP up to 128 MiB.")
    if apply and not confirmed:
        raise HTTPException(400, "Confirm simulated data and storage authorization.")
    def events():
        try:
            for event in run(file.file,name,user,apply):
                yield json.dumps(event)+"\n"
        except Invalid as exc:
            yield json.dumps({"error":str(exc)})+"\n"
        except Exception:
            yield json.dumps({"error":"Import stopped. Check archive integrity, database space and login before resuming."})+"\n"
    return StreamingResponse(events(),media_type="application/x-ndjson",headers={"Cache-Control":"no-store"})
