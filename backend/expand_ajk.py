"""Append labeled synthetic workshops without editing the input archive."""
import csv
import hashlib
import io
import random
import sys
from datetime import date, timedelta
from pathlib import Path
from statistics import mean
from zipfile import ZipFile, ZIP_DEFLATED


def read(z, name):
    return csv.DictReader(io.TextIOWrapper(z.open(name), encoding="utf-8-sig"))


def encode(fields, items):
    s = io.StringIO(newline="")
    w = csv.DictWriter(s, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    w.writerows(items)
    return s.getvalue().encode("utf-8-sig")


def append(z, out, name, items):
    raw = z.read(name)
    fields = read(z, name).fieldnames
    added = encode(fields, items).split(b"\n", 1)[1]
    out.writestr(name, raw.rstrip(b"\r\n") + b"\r\n" + added)


def fictional_name(subject_number, position):
    """Stable fictional aliases. Do not consume the workshop generator's RNG."""
    given = (
        "Ayesha Bilal Hira Zain Mahnoor Farhan Saira Usman Sana Danish "
        "Mariam Saad Anum Hamid Zoya Faisal Iqra Adeel Rabia Taimur "
        "Laiba Imran Nida Waqas Amna Asad Dua Kashif Sidra Haris "
        "Anila Fahad Kinza Ali Mehwish Irfan Bushra Salman Fatima Shahid "
        "Rida Nasir Alina Adnan Hina Zohaib Areeba Ahmed Samina Junaid "
        "Rimsha Saqib Madiha Kamran Inaya Naveed Anam Yasir Kiran Hamza "
        "Asma Umair Mehak Rizwan Zainab Arslan Noor Shayan Saba Nabeel "
        "Aiman Hassan Fariha Atif Aliza Rashid Uzma Shoaib Maira Haider "
        "Farah Shahzaib Tahira Qasim Amina Ahsan Iram Zeeshan Sehrish Asim "
        "Nimra Khurram Muneeba Jawad Zara Talha Saima Zubair"
    ).split()
    family = (
        "Abbasi Khawaja Mir Shah Bukhari Qureshi Malik Dar Mahmood Iqbal "
        "Kayani Siddiqui Rauf Hussain Baig Akhtar Farooq Yousaf Javed "
        "Rashid Aziz Saeed Anwar Khan Aslam Nawaz Akram Yasin Tariq"
    ).split()
    index = (subject_number - 1) * 7 + position
    return given[index] + " " + family[(index * 13 + 15) % len(family)]


def generate(i, subject, districts, rng):
    feedback, trainers, totals = {}, [], []
    for j, district in enumerate(districts):
        key = f"SIM-{i:02}-{j+1:02}"
        years = rng.randint(2, 23)
        quality = rng.gauss(0, .38)
        progress = rng.uniform(-.35, .35)
        sessions = []
        for k in range(20):
            start = date(2024,1,1) + timedelta(days=36*k + rng.randrange(28))
            duration = rng.choice([3,5])
            end = start + timedelta(days=duration-1)
            sid = f"{key}-W{k+1:02}"
            filename = f"Simulated/{start.year}/{sid}.csv"
            group = []
            shock = rng.gauss(0, .38)
            strength = rng.choice(["Examples","Discussion","Teaching materials","Practical work"])
            weakness = rng.choice(["Pacing","Practice time","Group work","Follow-up"])
            for p in range(25):
                pid = f"{sid}-P{p+1:02}"
                present = [rng.random()<.9 for _ in range(duration)]
                if not any(present):
                    present[0] = True
                pre = rng.randint(24,85)
                effect = quality + progress*k/19 + shock
                post = min(100,max(0,round(pre + 13 + 4*effect + rng.gauss(0,8)
                                          - 3*(duration-sum(present)))))
                rating = min(5,max(1,round(3.55 + effect + rng.gauss(0,.95))))
                label = "Positive" if rating>=4 else "Negative" if rating<=2 else "Neutral"
                comment = rng.choice({
                    "Positive":["The demonstration helped me plan my lesson.","I can use this activity in class."],
                    "Neutral":["The session was adequate but I wanted more practice.","A mixed experience overall."],
                    "Negative":["The pace made it hard to follow.","I needed clearer instructions."]
                }[label])
                row = dict(Region="AJK",Network="Simulation",District=district,Area=district,
                           Subject=subject,Session_ID=sid,Participant_ID=pid,School_ID=key+"-S"+str(p%5),
                           School_Name=f"Simulated school {key}-{p%5}",School_Level="High",
                           Target_Class="Class 10",Training_Topic=subject+" classroom practice",
                           Teaching_Subject=subject,Teaching_Experience_Years=rng.randint(1,25),
                           Training_Date=start,Training_End_Date=end,Duration_Days=duration,
                           Days_Attended=sum(present),Attendance_Rate_Percent=round(100*sum(present)/duration,2),
                           Participant_Session_ID=pid+"-V",Feedback_File=filename,Feedback_ID=pid+"-F",
                           Trainer_ID=key,Trainer_Name=fictional_name(i, j),Feedback_Date=end,
                           Rating_Out_of_5=rating,Pre_Training_Score_Percent=pre,
                           Post_Training_Score_Percent=post,Pre_Post_Gain_Percentage_Points=post-pre,
                           Participant_Feedback=comment,Language="English",Sentiment_Label=label,
                           Trainer_Feedback=f"{strength} and {weakness.lower()} were discussed.",
                           Strength_Theme=strength,Improvement_Theme=weakness,Trainer_Role="Lead",
                           Trainer_Count=1,Daily_Time_PKT="09:00-12:00",Trainer_Delivery="Online",
                           Delivery_Mode="Online")
                for d, mark in enumerate(present,1):
                    row[f"Day_{d}_Date"] = start+timedelta(days=d-1)
                    row[f"Day_{d}_Attendance"] = "Present" if mark else "Absent"
                group.append(row)
            counts = dict(group[0],Teachers_Enrolled=len(group))
            for d in range(1,duration+1):
                for status in ("Present","Absent"):
                    counts[f"Day_{d}_{status}"] = sum(r[f"Day_{d}_Attendance"]==status for r in group)
            totals.append(counts)
            feedback[filename] = group
            sessions.extend(group)
        profile = dict(sessions[0],Primary_Specialization=subject,
                       Highest_Qualification=rng.choice(["M.Ed.","B.Ed.","MA Education"]),
                       Years_of_Experience=years,Base_Area=district,Reporting_Scope="AJK",
                       Training_Sessions_Delivered=20,Participants_Feedback_Responses=len(sessions),
                       Areas_Served=1,Eligible_Levels="High",Lead_Workshops=20,Co_Trainer_Workshops=0)
        for metric in ("Attendance_Rate_Percent","Pre_Post_Gain_Percentage_Points","Feedback_Rating_Out_of_5"):
            field = metric.removeprefix("Feedback_")
            profile["Average_"+metric] = round(mean(r[field] for r in sessions),2)
        trainers.append(profile)
    return feedback, trainers, totals


def expand(path, target):
    rng = random.Random(42)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with ZipFile(path) as z, ZipFile(target,"x",compression=ZIP_DEFLATED) as out:
        districts = sorted({r["District"] for r in read(z,"Daily_Attendance.csv")})
        visits, daily = [], []
        for i, name in enumerate(sorted(n for n in z.namelist() if n.endswith(".zip")),1):
            buf = io.BytesIO()
            with ZipFile(io.BytesIO(z.read(name))) as a, ZipFile(buf,"w",compression=ZIP_DEFLATED) as b:
                masters = list(read(a,"Trainer_Master.csv"))
                if len(masters)!=3:
                    raise ValueError("Expected original three-specialist archive")
                subject = masters[0]["Primary_Specialization"]
                feedback, new, totals = generate(i,subject,rng.sample(districts,7),rng)
                example = next(n for n in a.namelist() if "/" in n and n.endswith(".csv"))
                fields = read(a,example).fieldnames
                for f in a.namelist():
                    if f not in ("Trainer_Master.csv","Teacher_Master.csv","Daily_Attendance.csv"):
                        b.writestr("Original_Trainer_Profiles.csv" if f=="Trainer_Profiles.csv" else f,a.read(f))
                group = [r for batch in feedback.values() for r in batch]
                for f, batch in feedback.items():
                    b.writestr(f,encode(fields,batch))
                append(a,b,"Trainer_Master.csv",new)
                append(a,b,"Teacher_Master.csv",group)
                append(a,b,"Daily_Attendance.csv",group)
                visits.extend(group)
                daily.extend(totals)
            out.writestr(name,buf.getvalue())
        append(z,out,"Daily_Attendance.csv",visits)
        append(z,out,"Daily_Counts.csv",daily)
        out.writestr("README.txt",f"""AJK simulation for research only. All records are simulated.
Added trainer names are fictional aliases. Any resemblance to real people is coincidental.
Original archive SHA256 {digest}
SIM- IDs identify new simulated records, seed 42. 14 subjects, 140 profiles,
{2626+len(daily)} workshops, {94937+len(visits)} visits, {222349+len(visits)} evaluations.
Original_Trainer_Profiles.csv covers original profiles only. Use Trainer_Master.csv
for all ten specialists per subject. New workshops have one lead trainer and
25 distinct simulated participants. Comments are templates. Ratings reflect
random trainer effects, drift and workshop and individual noise. Results
measure simulator behavior, not real-world effectiveness.
""")
    if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
        raise RuntimeError("Original changed")


if __name__=="__main__":
    expand(Path(sys.argv[1]),Path(sys.argv[2]))
