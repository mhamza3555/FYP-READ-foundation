
import argparse
import csv
import hashlib
import io
import math

from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from database.database import engine
from database import models as m


DATA_DIR = Path(__file__).resolve().parent / "data"


# =========================================================
# DATASET CONFIGURATION
# =========================================================

TRAINER_COLUMNS = [
    "Trainer_ID",
    "Trainer_Name",
    "Primary_Specialization",
    "Secondary_Specialization",
    "Highest_Qualification",
    "Years_of_Experience",
    "Region",
    "District",
    "Training_Sessions_Delivered",
    "Average_Pre_Post_Gain_Percentage_Points",
    "Average_Attendance_Rate_Percent",
    "Average_Feedback_Rating_Out_of_5",
]

FEEDBACK_COLUMNS = [
    "Feedback_ID",
    "Participant_ID",
    "Session_ID",
    "Trainer_Name",
    "Training_Date",
    "Subject",
    "Region",
    "District",
    "Delivery_Mode",
    "Rating_Out_of_5",
    "Participant_Feedback",
    "Language",
    "Sentiment_Label",
]

PRE = "Pre Assessment Score (Obtained Marks)"
POST = "Post Assessment Score (Obtained Marks)"
MAX = "Max Possible Score (Total Marks)"

ATTENDANCE_COLUMNS = [
    f"Day {i} Attendance" for i in range(1, 4)
]

QUESTION_COLUMNS = [
    f"Feedback St #{i}" for i in range(1, 17)
]

# Deliberately exclude CNIC, email, phone, DOB
# and participant names from the cloud staging data.
READ_COLUMNS = [
    "Sr #",
    "Province/State",
    "District",
    "Subject",
    "Specialization",
    PRE,
    POST,
    MAX,
    *ATTENDANCE_COLUMNS,
    *QUESTION_COLUMNS,
    "Comment",
]

SOURCES = {
    "trainer_master": (
        DATA_DIR / "Trainer_Master_Dataset.csv",
        TRAINER_COLUMNS,
    ),
    "participant_feedback": (
        DATA_DIR / "Participant_Training_Feedback_Dataset.csv",
        FEEDBACK_COLUMNS,
    ),
    "read_foundation": (
        DATA_DIR / "read_foundation"
        / "read_foundation_master.csv",
        READ_COLUMNS,
    ),
}


# =========================================================
# CSV LOADING
# =========================================================

def load_dataset(path, columns):

    if not path.is_file():
        raise FileNotFoundError(f"Dataset not found: {path.name}")

    content = path.read_bytes()
    file_hash = hashlib.sha256(content).hexdigest()

    reader = csv.DictReader(
        io.StringIO(content.decode("utf-8-sig"), newline="")
    )

    reader.fieldnames = [
        name.strip() for name in (reader.fieldnames or [])
    ]

    if len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise ValueError(f"Duplicate headers in {path.name}")

    missing = set(columns) - set(reader.fieldnames)

    if missing:
        raise ValueError(
            f"{path.name}: Missing columns: {sorted(missing)}"
        )

    rows = []

    for row in reader:

        if None in row or any(v is None for v in row.values()):
            raise ValueError(f"Malformed CSV row in {path.name}")

        clean = {
            key: (row.get(key) or "").strip()
            for key in columns
        }

        rows.append(clean)

    if not rows:
        raise ValueError(f"Empty dataset: {path.name}")

    return rows, file_hash


# =========================================================
# VALIDATION HELPERS
# =========================================================

def add_issue(issues, field, message, severity="error"):
    issues.append({
        "field_name": field,
        "issue_type": "validation",
        "issue_details": message,
        "severity": severity,
    })


def required(row, field, issues, max_length=None):

    value = row.get(field, "")

    if not value:
        add_issue(issues, field, "Required value missing.")

    elif max_length and len(value) > max_length:
        add_issue(issues, field, "Value exceeds length limit.")


def number(row, field, issues, low, high, integer=False):

    try:
        value = float(row[field])

        if not math.isfinite(value):
            raise ValueError

        if not low <= value <= high:
            raise ValueError

        if integer and not value.is_integer():
            raise ValueError

        return int(value) if integer else value

    except (ValueError, TypeError, KeyError):
        add_issue(
            issues,
            field,
            f"Expected a valid number between {low} and {high}."
        )
        return None


def normalize_date(value):

    if not value:
        return None

    formats = [
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%d/%m/%Y",
        "%d-%b-%y",
        "%d-%b-%Y",
        "%d-%m-%Y",
        "%m-%d-%Y",
    ]

    matches = set()

    for fmt in formats:
        try:
            matches.add(
                datetime.strptime(value, fmt).date().isoformat()
            )
        except ValueError:
            pass

    # Do not guess when day/month order is ambiguous.
    return next(iter(matches)) if len(matches) == 1 else None


# =========================================================
# DATASET VALIDATION
# =========================================================

def validate_trainers(rows):

    id_counts = Counter(
        row["Trainer_ID"].casefold() for row in rows
    )

    records = []

    for index, row in enumerate(rows, start=1):

        issues = []

        limits = {
            "Trainer_ID": 80,
            "Trainer_Name": 200,
            "Region": 120,
            "District": 120,
            "Primary_Specialization": 160,
        }

        for field, limit in limits.items():
            required(row, field, issues, limit)

        for field, limit in [
            ("Secondary_Specialization", 160),
            ("Highest_Qualification", 200),
        ]:
            if len(row[field]) > limit:
                add_issue(issues, field, "Value too long.")

        if id_counts[row["Trainer_ID"].casefold()] > 1:
            add_issue(issues, "Trainer_ID", "Duplicate trainer ID.")

        specs = {
            "Years_of_Experience": (0, 100, False),
            "Training_Sessions_Delivered": (0, 2147483647, True),
            "Average_Pre_Post_Gain_Percentage_Points": (
                -100, 100, False
            ),
            "Average_Attendance_Rate_Percent": (0, 100, False),
            "Average_Feedback_Rating_Out_of_5": (1, 5, False),
        }

        payload = row.copy()

        for field, (low, high, integer) in specs.items():
            payload[field] = number(
                row, field, issues, low, high, integer
            )

        records.append({
            "row_number": index,
            "source_id": row["Trainer_ID"],
            "payload": payload,
            "issues": issues,
            "status": "invalid" if issues else "valid",
        })

    return records


def validate_feedback(rows, trainer_rows):

    trainer_names = {
        row["Trainer_Name"].casefold()
        for row in trainer_rows
    }

    feedback_ids = Counter(
        row["Feedback_ID"].casefold() for row in rows
    )

    session_values = defaultdict(set)

    for row in rows:
        if row["Session_ID"]:
            session_values[row["Session_ID"]].add((
                row["Trainer_Name"].casefold(),
                row["Subject"].casefold(),
                row["District"].casefold(),
                row["Region"].casefold(),
            ))

    records = []

    for index, row in enumerate(rows, start=1):

        issues = []
        payload = row.copy()

        for field in [
            "Feedback_ID",
            "Participant_ID",
            "Session_ID",
            "Trainer_Name",
            "Participant_Feedback",
        ]:
            required(row, field, issues)

        for key, limit in [
            ("Feedback_ID", 80), ("Participant_ID", 80), ("Session_ID", 80),
            ("Region", 120), ("District", 120), ("Subject", 160),
            ("Language", 80), ("Sentiment_Label", 40),
        ]:
            if len(row[key]) > limit:
                add_issue(issues, key, "Value too long.")

        if feedback_ids[row["Feedback_ID"].casefold()] > 1:
            add_issue(issues, "Feedback_ID", "Duplicate ID.")

        payload["Rating_Out_of_5"] = number(
            row, "Rating_Out_of_5", issues, 1, 5
        )

        payload["normalized_date"] = normalize_date(
            row["Training_Date"]
        )

        if not payload["normalized_date"]:
            add_issue(
                issues,
                "Training_Date",
                "Missing, invalid or ambiguous date.",
                "warning",
            )

        if row["Trainer_Name"].casefold() not in trainer_names:
            add_issue(
                issues,
                "Trainer_Name",
                "No matching master trainer name.",
                "warning",
            )

        if len(session_values[row["Session_ID"]]) > 1:
            add_issue(
                issues,
                "Session_ID",
                "Conflicting session attributes.",
                "warning",
            )

        if row["Sentiment_Label"].casefold() not in {
            "positive", "negative", "neutral", "neutral/mixed"
        }:
            add_issue(
                issues,
                "Sentiment_Label",
                "Unexpected sentiment label.",
                "warning",
            )

        add_issue(
            issues,
            "Session_ID",
            "Trainer/session mapping is not verified.",
            "info",
        )

        invalid = any(
            issue["severity"] == "error" for issue in issues
        )

        records.append({
            "row_number": index,
            "source_id": row["Feedback_ID"],
            "payload": payload,
            "issues": issues,
            "status": "invalid" if invalid else "unlinked",
        })

    return records


def validate_read_foundation(rows):

    records = []

    source_keys = Counter(
        (row["District"].casefold(), row["Sr #"].casefold()) for row in rows
    )

    for index, row in enumerate(rows, start=1):

        issues = []
        payload = row.copy()

        for field in ["District", "Sr #", "Subject"]:
            required(row, field, issues)

        if len(row["Province/State"]) > 120:
            add_issue(issues, "Province/State", "Region name too long.")
        if len(row["District"]) + len(row["Sr #"]) + 1 > 120:
            add_issue(issues, "Sr #", "District and serial must fit a 120-character key.")
        if source_keys[(row["District"].casefold(), row["Sr #"].casefold())] > 1:
            add_issue(
                issues,
                "Sr #",
                "Duplicate district/source serial number."
            )

        maximum = number(row, MAX, issues, 0.01, 999999)

        if maximum is not None:
            payload[MAX] = maximum
            payload[PRE] = number(row, PRE, issues, 0, maximum)
            payload[POST] = number(row, POST, issues, 0, maximum)

        for field in ATTENDANCE_COLUMNS:

            value = row[field].title()

            if value not in {"Present", "Absent", "Late", "Leave"}:
                add_issue(issues, field, "Invalid attendance.")

            payload[field] = value

        for field in QUESTION_COLUMNS:

            raw = row[field].split("-", 1)[0].strip()

            if raw not in {"1", "2", "3", "4", "5"}:
                add_issue(
                    issues, field, "Expected rating from 1 to 5."
                )
            else:
                payload[field] = int(raw)

        add_issue(
            issues,
            "Session_ID",
            "Source dataset has no verified session/trainer ID.",
            "warning",
        )

        invalid = any(
            issue["severity"] == "error" for issue in issues
        )

        records.append({
            "row_number": index,
            "source_id": f"{row['District']}:{row['Sr #']}",
            "payload": payload,
            "issues": issues,
            "status": "invalid" if invalid else "unlinked",
        })

    return records


# =========================================================
# DATABASE LOOKUP TABLES
# =========================================================

def insert_unique(conn, table, values):

    if values:
        conn.execute(
            pg_insert(table).on_conflict_do_nothing(),
            values,
        )


def import_references(conn, family, records, batch_id):
    """Store only identities and places explicitly supplied in the source."""
    rows = [item["payload"] for item in records if item["status"] != "invalid"]
    if family == "participant_feedback":
        ids = sorted({row["Participant_ID"] for row in rows})
        insert_unique(conn, m.participants, [
            {"participant_id": key, "source_batch_id": batch_id} for key in ids
        ])

    region_key = "Province/State" if family == "read_foundation" else "Region"
    places = {
        (row[region_key], row["District"]) for row in rows
        if row[region_key] and row["District"]
    }
    if not places:
        return
    insert_unique(conn, m.regions, [
        {"region_name": name} for name in sorted({region for region, _ in places})
    ])
    regions = dict(conn.execute(
        select(m.regions.c.region_name, m.regions.c.region_id)
    ).all())
    insert_unique(conn, m.districts, [
        {"region_id": regions[region], "district_name": district}
        for region, district in sorted(places)
    ])


def import_trainers(conn, records, batch_id):

    rows = [
        record["payload"]
        for record in records
        if record["status"] == "valid"
    ]

    if not rows:
        return

    trainer_ids = [row["Trainer_ID"] for row in rows]

    existing = conn.execute(
        select(m.trainers.c.trainer_id).where(
            m.trainers.c.trainer_id.in_(trainer_ids)
        )
    ).scalars().all()

    if existing:
        raise RuntimeError(
            "Existing trainer IDs detected in a new file. "
            "A reviewed update workflow is required."
        )

    # Regions
    region_names = sorted({row["Region"] for row in rows})

    insert_unique(
        conn,
        m.regions,
        [{"region_name": name} for name in region_names],
    )

    region_map = dict(
        conn.execute(
            select(m.regions.c.region_name, m.regions.c.region_id)
        ).all()
    )

    # Districts
    district_keys = {
        (region_map[row["Region"]], row["District"])
        for row in rows
    }

    insert_unique(
        conn,
        m.districts,
        [
            {"region_id": region_id, "district_name": district}
            for region_id, district in district_keys
        ],
    )

    district_map = {
        (region_id, name): district_id
        for region_id, name, district_id in conn.execute(
            select(
                m.districts.c.region_id,
                m.districts.c.district_name,
                m.districts.c.district_id,
            )
        )
    }

    # Subjects
    subject_names = {
        row[field]
        for row in rows
        for field in [
            "Primary_Specialization",
            "Secondary_Specialization",
        ]
        if row[field]
    }

    insert_unique(
        conn,
        m.subjects,
        [{"subject_name": name} for name in sorted(subject_names)],
    )

    subject_map = dict(
        conn.execute(
            select(m.subjects.c.subject_name, m.subjects.c.subject_id)
        ).all()
    )

    trainers = []
    metrics = []

    for row in rows:

        trainers.append({
            "trainer_id": row["Trainer_ID"],
            "trainer_name": row["Trainer_Name"],
            "primary_subject_id": subject_map[
                row["Primary_Specialization"]
            ],
            "secondary_subject_id": subject_map.get(
                row["Secondary_Specialization"]
            ),
            "district_id": district_map[
                (region_map[row["Region"]], row["District"])
            ],
            "highest_qualification": row["Highest_Qualification"],
            "years_experience": row["Years_of_Experience"],
            "source_batch_id": batch_id,
        })

        metrics.append({
            "trainer_id": row["Trainer_ID"],
            "sessions_delivered": row["Training_Sessions_Delivered"],
            "average_learning_gain_pp":
                row["Average_Pre_Post_Gain_Percentage_Points"],
            "average_attendance_pct":
                row["Average_Attendance_Rate_Percent"],
            "average_feedback_rating":
                row["Average_Feedback_Rating_Out_of_5"],
            "source_batch_id": batch_id,
        })

    conn.execute(m.trainers.insert(), trainers)
    conn.execute(m.trainer_historical_metrics.insert(), metrics)


# =========================================================
# DATABASE IMPORT AND STAGING
# =========================================================

def save_batch(conn, family, path, file_hash, records):

    statement = (
        pg_insert(m.import_batches)
        .values(
            source_filename=path.name,
            dataset_family=family,
            file_sha256=file_hash,
            status="staged",
        )
        .on_conflict_do_nothing(
            index_elements=["dataset_family", "file_sha256"]
        )
        .returning(m.import_batches.c.batch_id)
    )

    batch_id = conn.execute(statement).scalar_one_or_none()

    if batch_id is None:
        print(f"{family}: Already imported/staged. Skipping.")
        return

    if family == "trainer_master":
        import_trainers(conn, records, batch_id)
    else:
        import_references(conn, family, records, batch_id)

    staged = []

    for record in records:

        status = record["status"]

        if family == "trainer_master" and status == "valid":
            status = "imported"

        source_id = record["source_id"]

        staged.append({
            "batch_id": batch_id,
            "source_row_number": record["row_number"],
            "source_record_id": (
                source_id if len(source_id) <= 120 else None
            ),
            "payload": record["payload"],
            "status": status,
        })

    inserted = conn.execute(
        m.staged_records.insert().returning(
            m.staged_records.c.source_row_number,
            m.staged_records.c.staged_id,
        ),
        staged,
    )

    staged_map = dict(inserted.all())

    issues = []

    for record in records:
        for issue in record["issues"]:
            issues.append({
                "staged_id": staged_map[record["row_number"]],
                **issue,
            })

    if issues:
        conn.execute(m.import_issues.insert(), issues)

    fully_imported = (
        family == "trainer_master"
        and all(r["status"] == "valid" for r in records)
    )

    conn.execute(
        update(m.import_batches)
        .where(m.import_batches.c.batch_id == batch_id)
        .values(
            status="imported" if fully_imported else "validated"
        )
    )

    print(f"{family}: {len(records)} records processed.")


# =========================================================
# MAIN PROGRAM
# =========================================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write validated data to PostgreSQL.",
    )

    args = parser.parse_args()

    datasets = {}

    for family, (path, columns) in SOURCES.items():

        rows, file_hash = load_dataset(path, columns)

        datasets[family] = {
            "path": path,
            "rows": rows,
            "file_hash": file_hash,
        }

    trainer_rows = datasets["trainer_master"]["rows"]

    validated = {
        "trainer_master": validate_trainers(trainer_rows),
        "participant_feedback": validate_feedback(
            datasets["participant_feedback"]["rows"],
            trainer_rows,
        ),
        "read_foundation": validate_read_foundation(
            datasets["read_foundation"]["rows"]
        ),
    }

    print("\n========== VALIDATION REPORT ==========\n")

    for family, records in validated.items():

        counts = Counter(
            record["status"] for record in records
        )

        print(f"Dataset: {family}")
        print(f"Total records: {len(records)}")
        print(f"Valid: {counts['valid']}")
        print(f"Invalid: {counts['invalid']}")
        print(f"Unlinked: {counts['unlinked']}")

        severities = Counter(
            issue["severity"]
            for record in records
            for issue in record["issues"]
        )

        print(f"Errors: {severities['error']}")
        print(f"Warnings: {severities['warning']}\n")

    if not args.apply:
        print("Dry run complete. No database changes made.")
        print("Use --apply to import approved datasets.")
        return

    if engine.dialect.name != "postgresql":
        raise RuntimeError("PostgreSQL connection required.")

    # All database writes are transactional.
    with engine.begin() as conn:
        conn.exec_driver_sql("SELECT pg_advisory_xact_lock(731240)")

        for family, records in validated.items():

            data = datasets[family]

            save_batch(
                conn,
                family,
                data["path"],
                data["file_hash"],
                records,
            )

    print("\nDatabase import completed successfully.")


if __name__ == "__main__":
    main()
