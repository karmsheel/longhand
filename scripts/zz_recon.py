import sqlite3, os, json, datetime

DB = os.path.expanduser(r"~/AppData/Local/hermes/state.db")
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
cur = con.cursor()

print("sessions sample:")
for r in cur.execute("select id, title, started_at, model, cwd, project_id, profile_name, message_count, tool_call_count from sessions order by started_at limit 5"):
    print("  ", r)

print("\nmessage shapes:")
for r in cur.execute("select role, tool_name, length(coalesce(content,'')), substr(coalesce(content,''),1,120) from messages where role in ('user','assistant') order by timestamp desc limit 6"):
    print("  ", r)
print()
for r in cur.execute("select role, tool_name, length(coalesce(content,'')), substr(coalesce(content,''),1,100) from messages where role='tool' order by timestamp desc limit 5"):
    print("  ", r)

print("\nflags:")
print(cur.execute("select active, compacted, count(*), sum(length(coalesce(content,''))) from messages group by 1,2").fetchall())

print("\ntoken-ish by month (chars of user+assistant+tool, active only):")
q = """select strftime('%Y-%m', s.started_at, 'unixepoch') as m, count(distinct s.id) sess, count(m2.id) msgs,
       sum(case when m2.role in ('user','assistant') then length(coalesce(m2.content,'')) else 0 end) ua,
       sum(length(coalesce(m2.content,''))) tot
from sessions s join messages m2 on m2.session_id=s.id
where coalesce(m2.active,1)=1
group by 1 order by 1"""
rows = cur.execute(q).fetchall()
for r in rows[-24:]:
    print("  ", r[0], "sess", r[1], "msgs", r[2], "user+asst chars", f"{r[3]:,}", "total chars", f"{r[4]:,}")
print("\nTOTAL months:", len(rows))
con.close()
