"""Trainer summaries are independent of workshop-level evidence."""
from hashlib import sha256
import json
from math import isfinite
from fastapi import HTTPException

FIELDS = """Trainer_ID Trainer_Name Primary_Specialization Secondary_Specialization
Highest_Qualification Years_of_Experience Region District Training_Sessions_Delivered
Average_Pre_Post_Gain_Percentage_Points Average_Attendance_Rate_Percent Average_Feedback_Rating_Out_of_5""".split()


def directory_rows(rows, kind):
    profiles = {}
    for i, row in rows:
        def check(ok, message):
            if not ok:
                raise HTTPException(422, f"Row {i}: {message}")
        def field(index):
            v = str(row[FIELDS[index]]).strip()
            check((v or index == 3) and len(v) <= 150 and "\x00" not in v, f"Check {FIELDS[index]}.")
            return v
        def number(index, low, high, integer=False):
            try:
                value = float(field(index))
            except ValueError:
                value = float("nan")
            check(isfinite(value) and low <= value <= high and (not integer or value.is_integer()),
                  f"Check {FIELDS[index]} ({low} to {high}).")
            return int(value) if integer else value
        external = field(0)
        key = "DIR-" + sha256((kind+"|"+external.casefold()).encode()).hexdigest()
        check(key not in profiles, "Duplicate Trainer_ID.")
        profile = dict(external=external, kind=kind, secondary=field(3), sessions=number(8,0,1000000,True),
                       gain=number(9,-100,100), attendance=number(10,0,100), rating=number(11,0,5))
        profiles[key] = (key,field(1),field(2),field(4),number(5,0,80),field(6),field(7),profile)
    return profiles


def import_profiles(conn, rows, digest, actor, save, kind, roster):
    from services.display_ids import labels
    profiles = directory_rows(rows, kind)
    existing = {key.casefold(): name.casefold() for key,name,_ in roster.values()}
    additions = []
    conflicts = 0
    for key, record in profiles.items():
        name = record[1].casefold()
        external = record[-1]["external"].casefold()
        if key in roster:
            if roster[key][1].casefold() != name:
                raise HTTPException(409, "An imported trainer ID has a different name. Check the file.")
            continue
        if existing.get(external) == name:
            continue
        conflicts += int(external in existing)
        additions.append((*record[:-1], json.dumps(record[-1])))
    if not additions:
        raise HTTPException(409, "All trainer IDs already exist. No changes made.")
    summary = dict(new_trainers=len(additions), skipped=len(rows)-len(additions), reused_ids=conflicts)
    preview = [dict(name=r[1], subject=r[2], district=r[6], sessions=profiles[r[0]][-1]["sessions"],
                    rating=profiles[r[0]][-1]["rating"]) for r in additions[:5]]
    if save:
        labels(conn, persist=True)
        conn.exec_driver_sql("ALTER TABLE ajk.trainers ADD COLUMN IF NOT EXISTS profile jsonb")
        conn.exec_driver_sql("""CREATE TABLE IF NOT EXISTS ajk.profile_batches
            (digest text, actor integer, source_type text, trainers integer, imported_at timestamptz default now(),
             primary key(digest,source_type))""")
        conn.exec_driver_sql("ALTER TABLE ajk.profile_batches ADD COLUMN IF NOT EXISTS preview jsonb")
        conn.exec_driver_sql("INSERT INTO ajk.profile_batches(digest,actor,source_type,trainers,preview) VALUES (%s,%s,%s,%s,%s::jsonb)",
                             (digest,actor["user_id"],kind,len(additions),json.dumps(preview)))
        conn.exec_driver_sql("""INSERT INTO ajk.trainers(id,name,subject,qualification,experience,region,district,profile)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s::jsonb)""", additions)
        labels(conn, persist=True)
    return dict(saved=save,summary=summary,digest=digest,preview=preview)

