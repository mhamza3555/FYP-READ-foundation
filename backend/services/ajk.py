"""Workshop analytics. Restart the API after replacing the archive."""
from collections import Counter
from threading import Lock
from functools import lru_cache, wraps
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text, column
import pandas as pd
from database.database import engine
from services.auth_service import require_user
from import_data import PRE, POST, MAX

router = APIRouter(dependencies=[Depends(require_user)])
PROFILE = """
SELECT t.id "Trainer_ID", t.name "Trainer_Name", t.subject "Primary_Specialization",
nullif(to_jsonb(t)->'profile'->>'secondary','') "Secondary_Specialization", t.qualification "Highest_Qualification",
t.experience "Years_of_Experience",t.region "Region",t.district "District",
count(distinct v.sid) "Training_Sessions_Delivered",
round(avg(v.post-v.pre)::numeric,2) "Average_Pre_Post_Gain_Percentage_Points",
round(avg(100.0*length(replace(v.attendance,'A',''))/length(v.attendance)),2) "Average_Attendance_Rate_Percent",
round(avg(f.rating),2) "Average_Feedback_Rating_Out_of_5"
FROM ajk.trainers t JOIN ajk.feedback f ON f.trainer=t.id JOIN ajk.visits v ON v.id=f.visit
GROUP BY t.id
UNION ALL
SELECT t.id,t.name,t.subject,nullif(p->>'secondary',''),t.qualification,t.experience,t.region,t.district,
       cast(p->>'sessions' as bigint),cast(p->>'gain' as numeric),cast(p->>'attendance' as numeric),
       cast(p->>'rating' as numeric)
FROM ajk.trainers t CROSS JOIN LATERAL (select to_jsonb(t)->'profile' as p) as saved
WHERE p is not null AND p <> 'null'::jsonb AND NOT EXISTS (select 1 from ajk.feedback f where f.trainer=t.id)
"""


def version():
    with engine.connect() as conn:
        return conn.exec_driver_sql("select digest from ajk.source").scalar_one()


def versioned(fn):
    lock = Lock()
    @lru_cache(maxsize=1)
    def cached(revision):
        return fn()

    @wraps(fn)
    def current():
        with lock:
            return cached(version())
    return current


def profiles_query():
    fields = ["Trainer_ID","Trainer_Name","Primary_Specialization","Secondary_Specialization",
              "Highest_Qualification","Years_of_Experience","Region","District",
              "Training_Sessions_Delivered","Average_Pre_Post_Gain_Percentage_Points",
              "Average_Attendance_Rate_Percent","Average_Feedback_Rating_Out_of_5"]
    return text(PROFILE).columns(*(column(k) for k in fields)).subquery("profiles")


@versioned
def source():
    with engine.connect() as conn:
        names = dict(conn.exec_driver_sql("select id,name from ajk.trainers").all())
        regions = dict(conn.exec_driver_sql("""
            select district,min(region) from ajk.trainers
            group by district having count(distinct region)=1""").all())
        fallback = "AJK" if set(regions.values()) == {"AJK"} else "Unknown"
        rows = conn.exec_driver_sql("""
            SELECT v.id,v.sid,v.participant,v.district,v.subject,v.day,v.pre,v.post,v.attendance,
            array_agg(distinct f.trainer order by f.trainer)
            FROM ajk.visits v JOIN ajk.feedback f ON v.id=f.visit
            GROUP BY v.id ORDER BY v.id""")
        records, links = [], {}
        for key,sid,participant,district,subject,day,pre,post,marks,ids in rows:
            records.append({"_batch":1,"_reference":key,"District":district,"Province/State":regions.get(district, fallback),
                            PRE:pre,POST:post,MAX:100,"marks":marks,
                            "verified_link":{"participant_id":participant,"session_id":sid}})
            links[1,participant,sid] = dict(session=sid,topic=subject,location=district,date=day,
                                          trainers={k:names[k] for k in ids},pre=pre,post=post,max=100)
        return records, links


def load_read_foundation():
    return pd.DataFrame(source()[0],columns=["District",PRE,POST])


@router.get("/api/read-foundation/attendance")
@versioned
def attendance():
    with engine.connect() as conn:
        marks = conn.exec_driver_sql("select attendance,count(*) from ajk.visits group by attendance").all()
    c = Counter()
    for code, n in marks:
        for mark in code:
            c[mark] += n
    pct = round(100*c["P"]/c.total(),2)
    return dict(participants=sum(n for _, n in marks),training_days=5,total_attendance_entries=c.total(),
                present=c["P"],absent=c["A"],late=0,leave=0,present_only_rate_percent=pct,
                present_or_late_rate_percent=pct)


@router.get("/api/read-foundation/feedback")
@versioned
def feedback():
    with engine.connect() as c:
        ratings = dict(c.exec_driver_sql("select rating,count(*) from ajk.feedback group by rating").all())
        sentiments = dict(c.exec_driver_sql("select sentiment,count(*) from ajk.feedback group by sentiment").all())
        n = sum(ratings.values())
        counts = dict(zip(["strongly_disagree","disagree","neutral","agree","strongly_agree"],
                          [ratings.get(i,0) for i in range(1,6)]))
        return dict(total_responses=n,average_rating=round(sum(i*v for i,v in ratings.items())/n,2),
                    response_counts=counts,sentiments=sentiments,ratings=ratings)


@router.get("/api/read-foundation/feedback/themes")
@versioned
def themes():
    with engine.connect() as c:
        data = c.exec_driver_sql("""
            select tag,sum(n)::bigint from (
              select strength tag,count(*) n from ajk.feedback group by strength
              union all
              select improvement,count(*) from ajk.feedback
              where improvement is distinct from strength group by improvement
            ) t where trim(tag)<>'' group by tag order by 2 desc, tag""").all()
    n = feedback()["total_responses"]
    return dict(total_comments_analyzed=n,theme_count=len(data),
                theme_summaries=[dict(theme=k,comment_count=v,percentage_of_comments=round(100*v/n,2))
                                 for k,v in data])


@router.get("/api/read-foundation/feedback/sentiment")
def comments(page: int=Query(1,ge=1), search: str=Query("",max_length=100), sentiment: str=""):
    filters, params = [], {"offset": (page-1)*10}
    if search:
        filters.append("strpos(lower(comment), lower(:q))>0")
        params["q"] = search
    if sentiment:
        filters.append("sentiment=:s")
        params["s"] = sentiment
    where = " where " + " and ".join(filters) if filters else ""
    total = None if search else (feedback()["sentiments"].get(sentiment, 0)
                                  if sentiment else feedback()["total_responses"])
    with engine.connect() as c:
        if total is None:
            total = c.execute(text("select count(*) from ajk.feedback"+where),params).scalar_one()
        rows = c.execute(text("select comment,sentiment,rating,strength,improvement from ajk.feedback"
                              + where + " order by id limit 10 offset :offset"), params).mappings()
        return dict(total=total, comments=[dict(row) for row in rows])


@router.get("/api/ajk/source")
@versioned
def inventory():
    with engine.connect() as c:
        totals = dict(c.exec_driver_sql("""select count(distinct sid) workshops,count(*) visits,
            count(distinct participant) teachers,count(distinct district) districts,
            count(distinct subject) subjects,(select count(*) from ajk.trainers) trainers,
            (select count(*) from ajk.feedback) evaluations,min(day) first_day,max(finish) last_day
            from ajk.visits""").mappings().one())
        preview = c.exec_driver_sql("""
            WITH workshops AS (
                SELECT sid, subject, district, day, count(*) AS participants,
                       round(avg(post-pre)::numeric, 1) AS gain
                FROM ajk.visits GROUP BY sid, subject, district, day
            ), recent AS (
                SELECT DISTINCT ON (subject) * FROM workshops
                ORDER BY subject, day DESC, sid
            ), sample AS (
                SELECT * FROM recent ORDER BY day DESC, sid LIMIT 5
            )
            SELECT s.subject,s.district,s.day,s.participants,s.gain,
                   (SELECT string_agg(DISTINCT t.name, ', ' ORDER BY t.name)
                    FROM ajk.visits v JOIN ajk.feedback f ON f.visit=v.id
                    JOIN ajk.trainers t ON t.id=f.trainer WHERE v.sid=s.sid) AS trainers
            FROM sample s ORDER BY s.day DESC,s.sid
        """).mappings()
        coverage = {"district": [], "subject": []}
        for group, label, workshops, visits in c.exec_driver_sql("""
            SELECT CASE WHEN grouping(district)=0 THEN 'district' ELSE 'subject' END,
                   coalesce(district,subject),count(distinct sid),count(*)
            FROM ajk.visits GROUP BY GROUPING SETS ((district),(subject))
        """):
            coverage[group].append(dict(label=label, workshops=workshops, visits=visits))
        return {**totals, "preview": [dict(row) for row in preview], "coverage": coverage}
