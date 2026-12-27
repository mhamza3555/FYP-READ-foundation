"""Public labels only. Archive keys stay intact for joins, uploads and ML."""
from database.database import engine
from services.ajk import versioned


def labels(conn, persist=False):
    if persist:
        conn.exec_driver_sql("""CREATE TABLE IF NOT EXISTS ajk.display_ids
            (kind text, original text, number integer,
             PRIMARY KEY(kind, original), UNIQUE(kind, number))""")
        conn.exec_driver_sql("LOCK TABLE ajk.display_ids IN EXCLUSIVE MODE")
    saved = {"TR": {}, "WS": {}}
    if conn.exec_driver_sql("select to_regclass('ajk.display_ids')").scalar():
        for kind, original, number in conn.exec_driver_sql("select kind, original, number from ajk.display_ids"):
            saved[kind][original] = number
    for kind, query in [("TR", "select id from ajk.trainers"),
                        ("WS", "select distinct sid from ajk.visits")]:
        current = saved[kind]
        missing = sorted(set(conn.exec_driver_sql(query).scalars()) - current.keys())
        additions = [(kind, key, n) for n, key in enumerate(missing, max(current.values(), default=0) + 1)]
        if additions and persist:
            conn.exec_driver_sql("insert into ajk.display_ids values (%s,%s,%s)", additions)
        current.update((key, n) for _, key, n in additions)
    return {kind: {key: f"{kind}-{n:04d}" for key, n in entries.items()}
            for kind, entries in saved.items()}


@versioned
def display_ids():
    with engine.connect() as conn:
        return labels(conn)
