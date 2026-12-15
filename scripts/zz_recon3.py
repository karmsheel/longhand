import sqlite3, os, re, collections
DB = os.path.expanduser(r"~/AppData/Local/hermes/state.db")
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
cur = con.cursor()
rows = cur.execute("""select id, session_id, length(content), substr(content,1,400) from messages
 where role='user' and coalesce(active,1)=1 and length(coalesce(content,'')) between 1000 and 16000
 order by random() limit 12""").fetchall()
for r in rows:
    print("LEN", r[2], "|", repr(r[3][:260].replace("\n","\\n")))
print("\n--- prefix histogram of user msgs ---")
c = collections.Counter()
for (content,) in cur.execute("select substr(coalesce(content,''),1,60) from messages where role='user' and coalesce(active,1)=1"):
    c[content.split("\n")[0][:45]] += 1
for k,v in c.most_common(25):
    print(f"  {v:5d}  {k!r}")
con.close()
