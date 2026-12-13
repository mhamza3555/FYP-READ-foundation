import io
import hashlib

from collections import Counter
from datetime import datetime, date
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from openpyxl import load_workbook

from fastapi import (
    APIRouter,
    UploadFile,
    File,
    Form,
    Response,
    HTTPException,
    Depends,
)

from sqlalchemy import select, text

from database.database import engine
from database import models as m

from services.auth_service import (
    admin_writer,
    require_admin,
    check_admin_session,
    require_trusted_origin,
)

from services.import_audit import (
    record_event,
    router as history_router,
)

from services.session_workbook import LINK_COLUMNS, process_register, register_template
from services.suitability import batch_reports, screen

from import_data import (
    SOURCES,
    READ_COLUMNS,
    validate_trainers,
    validate_feedback,
    validate_read_foundation,
    save_batch,
    add_issue,
)


# =========================================================
# ROUTER CONFIGURATION
# =========================================================

router = APIRouter(
    prefix="/api/imports",
    tags=["Dataset Management"],
)


MAX_FILE_SIZE = 5 * 1024 * 1024
MAX_UNCOMPRESSED_SIZE = 50 * 1024 * 1024
MAX_ROWS = 10000
MAX_COLUMNS = 100


# =========================================================
# EXCEL VALUE NORMALIZATION
# =========================================================

def normalize_value(value):

    if value is None:
        return ""

    if isinstance(value, datetime):
        return value.date().isoformat()

    if isinstance(value, date):
        return value.isoformat()

    if isinstance(value, float) and value.is_integer():
        return str(int(value))

    return str(value).strip()


# =========================================================
# READ EXCEL WORKBOOK
# =========================================================

def read_excel(content, required_columns):

    # Check decompressed size before opening the workbook.

    try:

        with ZipFile(io.BytesIO(content)) as archive:

            total_size = sum(
                item.file_size
                for item in archive.infolist()
            )

            if total_size > MAX_UNCOMPRESSED_SIZE:
                raise HTTPException(
                    status_code=413,
                    detail="Workbook is too large.",
                )

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid Excel workbook.",
        )

    try:

        workbook = load_workbook(
            io.BytesIO(content),
            read_only=True,
            data_only=False,
            keep_links=False,
        )

    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Unable to open Excel workbook.",
        )

    try:

        if not workbook.worksheets:
            raise HTTPException(400, "Workbook has no worksheets.")
        sheet = workbook.worksheets[0]

        if (
            sheet.max_row is not None
            and sheet.max_row > MAX_ROWS + 1
        ):
            raise HTTPException(
                status_code=413,
                detail="Workbook exceeds the row limit.",
            )

        if (
            sheet.max_column is not None
            and sheet.max_column > MAX_COLUMNS
        ):
            raise HTTPException(
                status_code=413,
                detail="Workbook exceeds the column limit.",
            )

        iterator = sheet.iter_rows(
            max_col=MAX_COLUMNS,
        )

        header_cells = next(iterator, None)

        if not header_cells:
            raise HTTPException(
                status_code=400,
                detail="Excel file is empty.",
            )

        headers = [
            normalize_value(cell.value)
            for cell in header_cells
        ]

        nonempty_headers = [
            name for name in headers if name
        ]

        if len(nonempty_headers) != len(
            set(nonempty_headers)
        ):
            raise HTTPException(
                status_code=400,
                detail="Duplicate column headers.",
            )

        missing = set(required_columns) - set(headers)

        if missing:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "Required columns are missing.",
                    "missing_columns": sorted(missing),
                },
            )

        positions = {
            name: headers.index(name)
            for name in required_columns
        }

        records = []
        row_numbers = []

        for row_number, cells in enumerate(
            iterator,
            start=2,
        ):

            if row_number > MAX_ROWS + 1:
                raise HTTPException(
                    status_code=413,
                    detail="Workbook exceeds the row limit.",
                )

            record = {}

            for name, position in positions.items():

                cell = cells[position]

                if cell.data_type == "f":
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            f"Formula detected at row "
                            f"{row_number}, column {name}. "
                            "Paste values instead of formulas."
                        ),
                    )

                if cell.data_type == "e":
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            f"Excel error at row "
                            f"{row_number}, column {name}."
                        ),
                    )

                record[name] = normalize_value(
                    cell.value
                )

            if not any(record.values()):
                continue

            records.append(record)
            row_numbers.append(row_number)

        if not records:
            raise HTTPException(
                status_code=400,
                detail="No dataset records found.",
            )

        return records, row_numbers

    except HTTPException:
        raise
    except (ValueError, KeyError, IndexError, TypeError, OSError, BadZipFile, ParseError):
        raise HTTPException(400, "Unable to read worksheet data.") from None
    finally:
        workbook.close()


# =========================================================
# EXISTING RECORD IDENTIFIERS
# =========================================================

def existing_ids(conn, family):

    s = m.staged_records
    b = m.import_batches

    query = (
        select(s.c.source_record_id)
        .select_from(
            s.join(
                b,
                s.c.batch_id == b.c.batch_id,
            )
        )
        .where(
            b.c.dataset_family == family,
            s.c.source_record_id.is_not(None),
        )
    )

    ids = {
        str(value).strip().casefold()
        for value in conn.execute(query).scalars()
    }

    if family == "trainer_master":

        ids.update(
            str(value).strip().casefold()

            for value in conn.execute(
                select(m.trainers.c.trainer_id)
            ).scalars()
        )

    return ids


# =========================================================
# RUN EXISTING DATASET VALIDATORS
# =========================================================

def validate_records(conn, family, rows):

    if family == "trainer_master":

        records = validate_trainers(rows)

    elif family == "participant_feedback":

        trainer_names = conn.execute(
            select(m.trainers.c.trainer_name)
        ).scalars().all()

        trainer_rows = [
            {"Trainer_Name": name}
            for name in trainer_names
        ]

        records = validate_feedback(
            rows,
            trainer_rows,
        )

    elif family == "read_foundation":

        records = validate_read_foundation(rows)

    else:

        raise HTTPException(
            status_code=400,
            detail="Unsupported dataset type.",
        )

    known_ids = set()
    read_keys = set()
    if family == "read_foundation":
        # District serials can be reused. Compare the full validated source
        # fields, ignoring Excel formatting, file name and later link metadata.
        staged = m.staged_records
        batches = m.import_batches
        previous = conn.execute(
            select(staged.c.payload)
            .select_from(staged.join(batches))
            .where(
                batches.c.dataset_family == family,
                batches.c.status.in_(["validated", "imported"]),
                staged.c.status.in_(["valid", "imported", "unlinked"]),
                staged.c.source_record_id.in_([item["source_id"] for item in records]),
            )
        ).scalars()
        read_keys = {tuple(row.get(key) for key in READ_COLUMNS) for row in previous}
    else:
        known_ids = existing_ids(conn, family)

    for record in records:

        source_id = record["source_id"].strip()

        if read_keys and tuple(record["payload"].get(key) for key in READ_COLUMNS) in read_keys:
            add_issue(record["issues"], "Sr #", "This assessment is already staged or imported.")

        if source_id.casefold() in known_ids:

            add_issue(
                record["issues"],
                "source_record_id",
                "Record ID already exists in the database.",
            )

        if not source_id or len(source_id) > 120:

            add_issue(
                record["issues"],
                "source_record_id",
                "Missing or excessively long source ID.",
            )

        if any(
            issue["severity"] == "error"
            for issue in record["issues"]
        ):

            record["status"] = "invalid"

    return records


# =========================================================
# BUILD VALIDATION REPORT
# =========================================================

def build_report(family, records):

    statuses = Counter(
        record["status"]
        for record in records
    )

    severities = Counter()
    issue_types = Counter()

    issue_examples = []

    for record in records:

        for issue in record["issues"]:

            severities[issue["severity"]] += 1

            issue_types[
                (
                    issue["severity"],
                    issue["field_name"],
                    issue["issue_details"],
                )
            ] += 1

            if len(issue_examples) < 50:

                issue_examples.append({
                    "row": record["row_number"],
                    **issue,
                })

    return {
        "dataset_family": family,
        "total_records": len(records),

        "valid_records": statuses["valid"],
        "invalid_records": statuses["invalid"],
        "unlinked_records": statuses["unlinked"],

        "errors": severities["error"],
        "warnings": severities["warning"],
        "informational": severities["info"],

        "issue_summary": [
            {
                "severity": severity,
                "field": field,
                "message": message,
                "count": count,
            }
            for (
                severity,
                field,
                message,
            ), count in issue_types.most_common()
        ],

        "issue_examples": issue_examples,

        "ready_for_import": statuses["invalid"] == 0,
        "suitability": screen(family, records),

        "applied": False,
    }


# =========================================================
# EXCEL UPLOAD ENDPOINT
# ADMINISTRATOR ACCESS ONLY
# =========================================================

def _process_upload(
    user,
    dataset_family,
    apply,
    authorized_for_storage,
    file,
):

    is_register = dataset_family == "session_links"
    if not is_register and dataset_family not in SOURCES:

        raise HTTPException(
            status_code=400,
            detail={
                "allowed_datasets": [*SOURCES, "session_links"]
            },
        )

    filename = (
        file.filename or ""
    ).replace("\\", "/").split("/")[-1]

    if not filename.lower().endswith(".xlsx"):

        raise HTTPException(
            status_code=400,
            detail="Only .xlsx files are supported.",
        )

    if len(filename) > 255:

        raise HTTPException(
            status_code=400,
            detail="Filename is too long.",
        )

    try:

        content = file.file.read(MAX_FILE_SIZE + 1)

    finally:

        file.file.close()

    if len(content) > MAX_FILE_SIZE:

        raise HTTPException(
            status_code=413,
            detail="Maximum file size is 5 MB.",
        )

    required_columns = LINK_COLUMNS if is_register else SOURCES[dataset_family][1]

    rows, row_numbers = read_excel(
        content,
        required_columns,
    )

    file_hash = hashlib.sha256(
        content
    ).hexdigest()

    with engine.begin() as conn:

        if apply:

            # Serialize upload writes to reduce races.

            conn.execute(
                text(
                    "SELECT pg_advisory_xact_lock(731240)"
                )
            )

        check_admin_session(conn, user)
        if apply and not authorized_for_storage:
            raise HTTPException(400, "Confirm authorization to store the data and assignments.")

        if is_register:
            report = process_register(conn, rows, row_numbers, apply)
            record_event(
                conn, user, report["dataset_family"],
                "link" if apply else "validate_links",
                "linked" if apply else "validated",
                report=report, batch_id=report["batch_id"],
            )
            return report

        records = validate_records(
            conn,
            dataset_family,
            rows,
        )

        # Preserve original Excel row numbers.

        for record, row_number in zip(
            records,
            row_numbers,
        ):

            record["row_number"] = row_number

        report = build_report(
            dataset_family,
            records,
        )

        if not apply:

            if report["invalid_records"] > 0:
                outcome = "validation_failed"
            else:
                outcome = "validated"

            record_event(
                conn=conn,
                user=user,
                family=dataset_family,
                action="validate",
                outcome=outcome,
                report=report,
            )

            report["message"] = (
                "Validation completed. "
                "No training records changed."
            )

            return report

        b = m.import_batches

        existing_batch = conn.execute(
            select(b.c.batch_id).where(
                b.c.dataset_family == dataset_family,
                b.c.file_sha256 == file_hash,
            )
        ).scalar_one_or_none()

        if existing_batch is not None:

            raise HTTPException(
                status_code=409,
                detail="This file has already been imported.",
            )

        if report["invalid_records"] > 0:

            raise HTTPException(
                status_code=422,
                detail=report,
            )

        save_batch(
            conn,
            dataset_family,
            Path(filename),
            file_hash,
            records,
        )

        batch_id = conn.execute(
            select(b.c.batch_id).where(
                b.c.dataset_family == dataset_family,
                b.c.file_sha256 == file_hash,
            )
        ).scalar_one()

        staged = dataset_family != "trainer_master"
        record_event(
            conn=conn,
            user=user,
            family=dataset_family,
            action="import",
            outcome="staged" if staged else "imported",
            report=report,
            batch_id=batch_id,
        )

        report["applied"] = True

        report["batch_id"] = batch_id
        report["message"] = (
            f"Saved batch #{batch_id} for session review. Download its register below."
            if staged else f"Imported trainer batch #{batch_id}."
        )

    return report


# =========================================================
# AUTHENTICATED AND AUDITED UPLOAD ENDPOINT
# =========================================================

@router.post(
    "/upload",
    dependencies=[
        Depends(require_trusted_origin),
    ],
)
def upload_dataset(
    dataset_family: str = Form(...),
    apply: bool = Form(False),
    authorized_for_storage: bool = Form(False),
    file: UploadFile = File(...),
    user: dict = Depends(admin_writer),
):
    try:

        return _process_upload(
            user=user,
            dataset_family=dataset_family,
            apply=apply,
            authorized_for_storage=authorized_for_storage,
            file=file,
        )

    except HTTPException as exc:

        report = (
            exc.detail
            if isinstance(exc.detail, dict)
            else {}
        )

        family = (
            dataset_family
            if dataset_family in SOURCES or dataset_family == "session_links"
            else "unsupported"
        )

        with engine.begin() as conn:

            record_event(
                conn=conn,
                user=user,
                family=family,
                action=("link" if apply else "validate_links")
                if dataset_family == "session_links" else ("import" if apply else "validate"),
                outcome="rejected",
                status_code=exc.status_code,
                report=report,
            )

        raise

    finally:
        file.file.close()


@router.get("/quality", dependencies=[Depends(require_admin)])
def get_quality(response: Response):
    response.headers["Cache-Control"] = "no-store"
    with engine.connect() as conn:
        return {"batches": batch_reports(conn)}


@router.get("/register/{batch_id}", dependencies=[Depends(require_admin)])
def download_register(batch_id: int):
    with engine.connect() as conn:
        workbook = register_template(conn, batch_id)
    return Response(
        content=workbook,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="session-register-{batch_id}.xlsx"',
            "Cache-Control": "no-store",
        },
    )


router.include_router(history_router)
