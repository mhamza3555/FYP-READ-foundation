"""Atomic local import of the AJK daily archive. Legacy schemas are never modified."""
from collections import Counter
import csv
from io import BytesIO, TextIOWrapper
from zipfile import ZipFile
from pathlib import Path
import hashlib
import sys
from database.database import engine


def rows(z, name):
    with z.open(name) as stream:
        yield from csv.DictReader(TextIOWrapper(stream, encoding="utf-8-sig"))


def check(ok, error):
    if not ok:
        raise ValueError(error)


def load(path):
    check(engine.url.host in {"127.0.0.1", "localhost"}, "Local database required")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with ZipFile(path) as z, engine.begin() as conn:
        manifest = z.read("README.txt").decode("utf-8-sig")
        expanded = "Original archive SHA256 " in manifest
        if expanded and conn.exec_driver_sql("select to_regnamespace('ajk') is not null").scalar():
            current = conn.exec_driver_sql("select digest from ajk.source").scalar_one()
            check("Original archive SHA256 "+current in manifest, "Source mismatch")
            conn.exec_driver_sql("ALTER SCHEMA ajk RENAME TO ajk_before_expansion")
        conn.exec_driver_sql("CREATE SCHEMA ajk")
        conn.exec_driver_sql("""CREATE TABLE ajk.source (digest text primary key);
        CREATE TABLE ajk.trainers (id text primary key, name text, subject text, qualification text,
        experience float, region text, district text);
        CREATE TABLE ajk.visits (id text primary key, sid text, participant text, area text,
        district text, subject text, day date, finish date, attendance text, pre float, post float,
        unique(sid,participant));
        CREATE TABLE ajk.feedback (id text primary key, visit text references ajk.visits,
        trainer text references ajk.trainers, rated date, rating int check(rating between 1 and 5),
        comment text, sentiment text, strength text, improvement text, unique(visit,trainer))""")
        conn.exec_driver_sql("INSERT INTO ajk.source VALUES (%s)", (digest,))
        visits, trainers, scores = {}, {}, {}
        counts = Counter()
        for r in rows(z, "Daily_Attendance.csv"):
            k = r["Participant_Session_ID"]
            n = int(r["Duration_Days"])
            days = "".join({"Present":"P","Absent":"A"}[r[f"Day_{i}_Attendance"]] for i in range(1,n+1))
            check(k not in visits and 1 <= n <= 5 and days.count("P")==int(r["Days_Attended"])
                  and r["Region"]=="AJK", "Invalid attendance")
            visits[k] = (k,r["Session_ID"],r["Participant_ID"],r["Area"],r["District"],r["Subject"],
                         r["Training_Date"],r["Training_End_Date"],days)
            for i, mark in enumerate(days, 1):
                counts[r["Session_ID"], i, mark] += 1
        for r in rows(z,"Daily_Counts.csv"):
            for i in range(1,int(r["Duration_Days"])+1):
                for mark,label in [("P","Present"),("A","Absent")]:
                    check(counts.pop((r["Session_ID"],i,mark),0)==int(r[f"Day_{i}_{label}"]), "Day count")
        check(not counts, "Unmatched daily totals")
        archives = [x for x in z.namelist() if x.endswith(".zip")]
        for name in archives:
            with ZipFile(BytesIO(z.read(name))) as a:
                for r in rows(a,"Trainer_Master.csv"):
                    k = r["Trainer_ID"]
                    check(k not in trainers,"Duplicate trainer")
                    trainers[k] = tuple(r[f] for f in ("Trainer_ID","Trainer_Name","Primary_Specialization",
                        "Highest_Qualification","Years_of_Experience","Region","District"))
        with conn.connection.driver_connection.cursor() as cur:
            with cur.copy("COPY ajk.trainers FROM STDIN") as cp:
                for row in trainers.values():
                    cp.write_row(row)
            # Stream evaluations into a temporary table until all paired scores are verified.
            cur.execute("CREATE TEMP TABLE incoming AS SELECT * FROM ajk.feedback WITH NO DATA")
            with cur.copy("COPY incoming FROM STDIN") as cp:
                for name in archives:
                    with ZipFile(BytesIO(z.read(name))) as a:
                        for f in a.namelist():
                            if "/" not in f or not f.endswith(".csv"):
                                continue
                            for r in rows(a,f):
                                k,t = r["Participant_Session_ID"],r["Trainer_ID"]
                                v = visits[k]
                                check(v[1]==r["Session_ID"] and v[2]==r["Participant_ID"] and
                                      v[5]==r["Subject"]==trainers[t][2] and v[4]==r["District"] and
                                      trainers[t][1]==r["Trainer_Name"], "Feedback mismatch")
                                pair = tuple(float(r[s+"_Training_Score_Percent"]) for s in ["Pre","Post"])
                                check(scores.setdefault(k,pair)==pair and all(0<=x<=100 for x in pair),"Scores")
                                cp.write_row((r["Feedback_ID"],k,t,r["Feedback_Date"],r["Rating_Out_of_5"],
                                              r["Participant_Feedback"],r["Sentiment_Label"],
                                              r["Strength_Theme"],r["Improvement_Theme"]))
            with cur.copy("COPY ajk.visits FROM STDIN") as cp:
                for k,v in visits.items():
                    cp.write_row(v+scores[k])
            cur.execute("INSERT INTO ajk.feedback SELECT * FROM incoming")
            print("Loaded",len(trainers),len(visits),cur.rowcount)
            check((len(trainers),len(visits),cur.rowcount)==((140,143937,271349) if expanded else (42,94937,222349)),"Unexpected archive totals")
            cur.execute("SELECT subject,count(*) FROM ajk.trainers GROUP BY subject")
            groups = cur.fetchall()
            check(len(groups)==14 and all(n==(10 if expanded else 3) for _,n in groups),"Subject coverage")
            cur.execute("SELECT count(distinct sid) FROM ajk.visits")
            check(cur.fetchone()[0]==(4586 if expanded else 2626),"Workshop totals")
            cur.execute("DROP TABLE pg_temp.incoming")
            cur.execute("CREATE INDEX ON ajk.feedback(trainer); CREATE INDEX ON ajk.visits(sid)")


if __name__ == "__main__":
    load(Path(sys.argv[1]))
