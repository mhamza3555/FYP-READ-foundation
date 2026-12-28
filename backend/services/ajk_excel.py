"""Admin-only Excel intake for complete AJK workshops."""
from datetime import date, datetime
from hashlib import sha256
import csv
from io import BytesIO, StringIO
from math import isfinite
from zipfile import ZipFile
import re

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, Form
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.xml import DEFUSEDXML
from sqlalchemy.exc import IntegrityError

from database.database import engine
from services.display_ids import labels
from services.trainer_upload import FIELDS, import_profiles
from services.auth_service import require_admin, require_trusted_origin, admin_writer, check_admin_session

router = APIRouter(prefix="/api/ajk/excel", dependencies=[Depends(require_admin)])
COLUMNS = """Session_ID Training_Date Training_End_Date Subject District Area Participant_ID
Trainer_ID Trainer_Name Highest_Qualification Years_of_Experience Trainer_District
Day_1_Attendance Day_2_Attendance Day_3_Attendance Day_4_Attendance Day_5_Attendance
Pre_Training_Score_Percent Post_Training_Score_Percent Rating_Out_of_5
Participant_Feedback Sentiment_Label Strength_Theme Improvement_Theme""".split()
LIMIT = 5*1024*1024


@router.get("/template")
def template():
    book = Workbook()
    sheet = book.active
    sheet.title = "Workshops"
    sheet.append(COLUMNS)
    sheet.freeze_panes = "B2"
    for cell in sheet[1]:
        cell.fill = PatternFill("solid", fgColor="007E94")
        cell.font = Font(color="FFFFFF", bold=True)
        sheet.column_dimensions[get_column_letter(cell.column)].width = max(19,len(cell.value)+5)
    for col in ("A","G","H"):
        sheet.column_dimensions[col].number_format = "@"
    from openpyxl.comments import Comment
    for cell in sheet[1]:
        if cell.value.startswith("Day_"):
            cell.comment = Comment("Present or Absent. Leave blank outside workshop dates.","AJK")
        if cell.value in ("Trainer_Name","Highest_Qualification","Years_of_Experience","Trainer_District"):
            cell.comment = Comment("Required when adding a new trainer.","AJK")
    buffer = BytesIO()
    book.save(buffer)
    return Response(buffer.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition":"attachment; filename=READ_Workshops.xlsx"})


@router.get("/template.csv")
def csv_template(trainers: bool=False):
    return Response(("\ufeff"+",".join(FIELDS if trainers else COLUMNS)+"\r\n").encode(), media_type="text/csv",
        headers={"Content-Disposition":"attachment; filename=Import_Template.csv"})


def parse_table(table):
    records = []
    headers = None
    canonical = {name.lower(): name for name in COLUMNS + FIELDS}
    for i, values in table:
        if i > 10001 or len(values) > 64:
            raise HTTPException(413,"Maximum 10,000 rows and 64 columns.")
        if not any(str(v).strip() for v in values):
            continue
        if headers is None:
            if str(values[0]).startswith(("AJK", "Includes test records")) and "Training overview" in values:
                raise HTTPException(422,"This is a dashboard summary. Upload individual workshop rows using the template.")
            headers = [canonical.get(re.sub(r" +","_",str(v).strip().lower()),str(v).strip()) for v in values]
            names = list(filter(None,headers))
            expected = FIELDS if "Primary_Specialization" in names or "Session_ID" not in names else COLUMNS
            missing = [k for k in expected if k not in names]
            if missing:
                raise HTTPException(422,"Missing columns: "+", ".join(missing[:3])+". Check the template.")
            if len(set(names)) != len(names) or set(names) != set(expected):
                raise HTTPException(422,"Remove duplicate or extra columns. Use the template headings.")
            continue
        if any(str(v).strip() and (j>=len(headers) or not headers[j]) for j,v in enumerate(values)):
            raise HTTPException(422,f"Row {i}: data outside template columns.")
        records.append((i,dict(zip(headers,values+[""]*len(headers)))))
    if not records:
        raise HTTPException(422,"Enter at least one evaluation below the headings.")
    return records


def read_csv(content):
    try:
        raw = content.decode("utf-8-sig")
        if "\x00" in raw:
            raise HTTPException(422,"Save the file as UTF-8 CSV.")
        first = raw.partition("\n")[0]
        delimiter = max([",",";","\t"], key=first.count)
        reader = csv.reader(StringIO(raw,newline=""), delimiter=delimiter, strict=True)
        return parse_table(enumerate(reader,1))
    except (UnicodeDecodeError, csv.Error) as exc:
        raise HTTPException(422,"Check the CSV quoting and save as UTF-8.") from exc


def combine(sheets):
    result = []
    for index, table in enumerate(sheets,1):
        try:
            records = parse_table(table)
        except HTTPException as exc:
            raise HTTPException(exc.status_code, f"Sheet {index}: {exc.detail}") from exc
        if result and result[0][1].keys() != records[0][1].keys():
            raise HTTPException(422,"Upload trainer and workshop sheets separately.")
        result.extend(records)
        if len(result)>10000:
            raise HTTPException(413,"Maximum 10,000 rows across all sheets.")
    if not result:
        raise HTTPException(422,"No worksheets found.")
    return result


def read_xls(content):
    import xlrd
    try:
        with xlrd.open_workbook(file_contents=content,on_demand=True) as book:
            def table(sheet):
                if sheet.ncols>64 or sheet.nrows>10001:
                    raise HTTPException(413,"Maximum 10,000 rows and 64 columns.")
                for i in range(sheet.nrows):
                    values = []
                    for cell in sheet.row(i):
                        v = cell.value
                        if cell.ctype==xlrd.XL_CELL_DATE:
                            v = xlrd.xldate_as_datetime(v,book.datemode)
                        elif cell.ctype==xlrd.XL_CELL_ERROR:
                            raise HTTPException(422,f"Excel error on row {i+1}.")
                        elif isinstance(v,float) and v.is_integer():
                            v = int(v)
                        values.append(v)
                    yield i+1,values
            return combine(table(book.sheet_by_index(i)) for i in range(book.nsheets))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422,"Invalid XLS file. Save as XLSX and retry.") from exc


def read_rows(content):
    if not DEFUSEDXML:
        raise HTTPException(503,"Install defusedxml before importing Excel.")
    try:
        with ZipFile(BytesIO(content)) as archive:
            if len(archive.infolist())>200 or sum(i.file_size for i in archive.infolist())>25*1024**2:
                raise HTTPException(413,"Workbook too large. Split it into smaller files.")
            if any(n.lower().endswith("vbaproject.bin") for n in archive.namelist()):
                raise HTTPException(422,"Macros are not accepted.")
        book = load_workbook(BytesIO(content),read_only=True,data_only=False,keep_links=False)
        try:
            def table(sheet):
                sheet.reset_dimensions()
                for i,cells in enumerate(sheet.iter_rows(),1):
                    if any(c.data_type in ("f","e") for c in cells):
                        raise HTTPException(422,f"Row {i}: paste values, without formulas or Excel errors.")
                    yield i,[c.value if c.value is not None else "" for c in cells]
            return combine(table(sheet) for sheet in book.worksheets)
        finally:
            book.close()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422,"Unreadable workbook. Save as a standard .xlsx file.") from exc


def prepare(rows, trainers, codes=None):
    by_code = {code: key for key, code in (codes or {}).items()}
    people, workshops, visits, ratings = {}, {}, {}, {}
    for number,row in rows:
        def check(ok,msg):
            if not ok:
                raise HTTPException(422,f"Row {number}: {msg}")
        def field(k,required=True):
            s = str(row[k]).strip()
            check(not required or s,f"{k} is required.")
            check(len(s)<=(3000 if k=="Participant_Feedback" else 120),f"{k} too long.")
            return s
        def identifier(k):
            v = field(k)
            check(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}",v),f"Invalid {k}.")
            return v
        def numeric(k,low,high):
            try:
                value = float(field(k))
            except ValueError:
                value = float("nan")
            check(isfinite(value) and low<=value<=high,f"{k} must be between {low} and {high}.")
            return value
        def calendar(k):
            v = row[k]
            if isinstance(v,datetime):
                return v.date()
            try:
                return date.fromisoformat(str(v).strip())
            except ValueError:
                check(False,f"{k} needs an Excel date or YYYY-MM-DD.")
        sid, pid, tid = map(identifier,("Session_ID","Participant_ID","Trainer_ID"))
        if re.fullmatch(r"TR-[0-9]{4,}", tid, re.I):
            original = by_code.get(tid.upper())
            check(original is not None, "Unknown trainer code. Use a unique external ID for new trainers.")
            check(tid not in trainers or tid == original, "Ambiguous trainer code.")
            tid = original
        check(not re.fullmatch(r"WS-[0-9]{4,}", sid, re.I), "Use an external ID for new workshops.")
        day,finish = calendar("Training_Date"),calendar("Training_End_Date")
        duration = (finish-day).days+1
        check(1<=duration<=5,"Workshop must span one to five consecutive days.")
        subject,district,area = map(field,("Subject","District","Area"))
        session = (day,finish,subject,district,area)
        check(workshops.setdefault(sid,session)==session,"Conflicting workshop dates, subject or location.")
        marks = ""
        for d in range(1,6):
            status = field(f"Day_{d}_Attendance",False).lower()
            if d<=duration:
                check(status in ("present","absent","p","a"),f"Day {d} needs Present or Absent.")
                marks+=status[0].upper()
            else:
                check(not status,f"Leave day {d} blank after the workshop ends.")
        check("P" in marks,"An evaluation requires at least one day attended.")
        name = field("Trainer_Name",False)
        if tid in trainers or tid in people:
            existing = trainers.get(tid) or people[tid]
            check(existing[2]==subject and (not name or existing[1]==name),"Trainer ID, name or subject mismatch.")
        else:
            check(name,"Enter a name for this new trainer.")
            people[tid] = (tid,name,subject,field("Highest_Qualification"),
                           numeric("Years_of_Experience",0,80),"AJK",field("Trainer_District"))
        vid = "XL-"+sha256(f"{sid}:{pid}".encode()).hexdigest()
        visit = (vid,sid,pid,area,district,subject,day,finish,marks,
                 numeric("Pre_Training_Score_Percent",0,100),numeric("Post_Training_Score_Percent",0,100))
        check(visits.setdefault(vid,visit)==visit,"Inconsistent attendance or scores for this visit.")
        fid = "XL-"+sha256(f"{vid}:{tid}".encode()).hexdigest()
        check(fid not in ratings,"Duplicate participant and trainer in the same workshop.")
        score = numeric("Rating_Out_of_5",1,5)
        check(score.is_integer(),"Rating must be a whole number.")
        ratings[fid] = (fid,vid,tid,finish,int(score),field("Participant_Feedback",False),
                        field("Sentiment_Label",False) or "Unlabelled",field("Strength_Theme",False),
                        field("Improvement_Theme",False))
    return workshops,people,visits,ratings


def workshop_sample(records):
    groups = {}
    for sid, subject, district, day, vid, gain, trainer in records:
        sid = (sid, subject, district, day)
        if sid not in groups and len(groups) == 5:
            continue
        gains, names = groups.setdefault(sid, ({}, set()))
        gains[vid] = gain
        names.add(trainer)
    # Each co-taught visit contributes once to the average.
    return [dict(subject=subject, district=district, day=day, trainers=", ".join(sorted(names)),
                 participants=len(gains), gain=round(sum(gains.values()) / len(gains), 1))
            for (sid, subject, district, day), (gains, names) in groups.items()]


def process(conn, rows, digest, actor, save, kind):
    conn.exec_driver_sql("select pg_advisory_xact_lock(1649273)")
    check_admin_session(conn,actor)
    roster = {r[0]:tuple(r) for r in conn.exec_driver_sql("select id,name,subject from ajk.trainers")}
    if "Primary_Specialization" in rows[0][1]:
        return import_profiles(conn,rows,digest,actor,save,kind,roster)
    workshops,people,visits,ratings = prepare(rows,roster,labels(conn)["TR"])
    if people:
        regions = dict(conn.exec_driver_sql("""
            select district,min(region) from ajk.trainers
            group by district having count(distinct region)=1""").all())
        for tid, person in people.items():
            if person[6] in regions:
                people[tid] = (*person[:5], regions[person[6]], person[6])
            elif len(set(regions.values())) > 1:
                raise HTTPException(422, "Choose a known trainer district for this dataset.")
    if conn.exec_driver_sql("select 1 from ajk.visits where sid=any(%s) limit 1",(list(workshops),)).first():
        raise HTTPException(409,"Workshop ID already stored. Upload only complete new workshops.")
    summary = dict(workshops=len(workshops),new_trainers=len(people),visits=len(visits),evaluations=len(ratings))
    registered = set(roster) & {r[2] for r in ratings.values()}
    if registered:
        allowed = set()
        if conn.exec_driver_sql("select to_regclass('ajk.excel_batches')").scalar():
            allowed = {r[0] for r in conn.exec_driver_sql("""
                select distinct f.trainer from ajk.excel_batches b
                join ajk.visits v on v.sid=any(b.sessions)
                join ajk.feedback f on f.visit=v.id
                where b.source_type='operational'""")}
        allowed.update(r[0] for r in conn.exec_driver_sql(
            "select id from ajk.trainers t where to_jsonb(t)->'profile'->>'kind'='operational'"))
        if (kind=="operational" and registered-allowed) or (kind=="simulated" and registered & allowed):
            raise HTTPException(409,"Trainer ID belongs to a different source. Use separate IDs for operational and simulated trainers.")
    if save:
        labels(conn, persist=True)
        conn.exec_driver_sql("""create table if not exists ajk.excel_batches
            (digest text primary key, actor integer, imported_at timestamptz default now(),
             source_type text, sessions text[], evaluations integer)""")
        conn.exec_driver_sql("insert into ajk.excel_batches(digest,actor,source_type,sessions,evaluations) values (%s,%s,%s,%s,%s)",
                             (digest,actor["user_id"],kind,list(workshops),len(ratings)))
        if people:
            conn.exec_driver_sql("insert into ajk.trainers(id,name,subject,qualification,experience,region,district) values (%s,%s,%s,%s,%s,%s,%s)",list(people.values()))
        conn.exec_driver_sql("insert into ajk.visits values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",list(visits.values()))
        conn.exec_driver_sql("insert into ajk.feedback values (%s,%s,%s,%s,%s,%s,%s,%s,%s)",list(ratings.values()))
        labels(conn, persist=True)
        old = conn.exec_driver_sql("select digest from ajk.source for update").scalar_one()
        conn.exec_driver_sql("update ajk.source set digest=%s",(sha256((old+digest).encode()).hexdigest(),))
    trainers = {**roster, **people}
    sample = workshop_sample(
        (v[1], v[5], v[4], v[6], v[0], v[10]-v[9], trainers[r[2]][1])
        for r in ratings.values() for v in [visits[r[1]]])
    return dict(saved=save,summary=summary,digest=digest,preview=sample)


@router.post("",dependencies=[Depends(require_trusted_origin)])
def upload(file: UploadFile, kind: str=Form(...), confirm: str=Form(""), actor: dict=Depends(admin_writer)):
    if kind not in ("simulated","operational"):
        raise HTTPException(422,"Specify the record source.")
    if not (file.filename or "").lower().endswith((".xlsx",".xls",".csv")):
        raise HTTPException(422,"Choose XLSX, XLS or CSV.")
    data = file.file.read(LIMIT+1)
    if len(data)>LIMIT:
        raise HTTPException(413,"Maximum upload size is 5 MB.")
    digest = sha256(data).hexdigest()
    if confirm and confirm!=digest:
        raise HTTPException(409,"File changed. Preview it again.")
    reader = {"csv":read_csv,"xls":read_xls,"xlsx":read_rows}[file.filename.lower().rsplit(".",1)[1]]
    rows = reader(data)
    try:
        with engine.begin() as conn:
            return process(conn,rows,digest,actor,bool(confirm),kind)
    except IntegrityError as exc:
        raise HTTPException(409,"Conflicting IDs. No rows saved.") from exc


@router.get("/history")
def history():
    with engine.connect() as conn:
        rows = []
        if conn.exec_driver_sql("select to_regclass('ajk.excel_batches')").scalar():
            rows.extend(conn.exec_driver_sql("""select imported_at,source_type,
                sessions[1:5] as ids,cardinality(sessions) as workshops,evaluations from ajk.excel_batches
                order by imported_at desc limit 10""").mappings())
        if conn.exec_driver_sql("select to_regclass('ajk.profile_batches')").scalar():
            rows.extend(conn.exec_driver_sql("""select imported_at,source_type,trainers,to_jsonb(b)->'preview' as preview
                from ajk.profile_batches b order by imported_at desc limit 10""").mappings())
        batches = sorted(map(dict,rows),key=lambda r:r["imported_at"],reverse=True)[:10]
        for batch in batches:
            if "ids" in batch:
                batch["preview"] = workshop_sample(conn.exec_driver_sql("""
                    SELECT v.sid,v.subject,v.district,v.day,v.id,v.post-v.pre,t.name
                    FROM ajk.visits v JOIN ajk.feedback f ON f.visit=v.id
                    JOIN ajk.trainers t ON t.id=f.trainer
                    WHERE v.sid=ANY(%s) ORDER BY v.day,v.sid""",(batch.pop("ids"),)))
        return batches
