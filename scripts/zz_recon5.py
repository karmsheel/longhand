import sqlite3, os, re
DB = os.path.expanduser(r"~/AppData/Local/hermes/state.db")
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
cur = con.cursor()
def show(pat, n=1, span=700):
    rows = cur.execute("select content from messages where role='user' and coalesce(active,1)=1 and content like ? limit ?", (pat+"%", n)).fetchall()
    for (c,) in rows:
        print("="*30, pat)
        print(repr(c[:span]))
        print("...")
        print(repr(c[-400:]))
for p in ["<system_instructions>", "[System context", "[IMPORTANT: You are running", "# Instructions (read first)", "You just executed tool calls", "Your previous final response was rejected", "rewrite your last message"]:
    show(p)
print("\nheads/tails of a normal short user msg:")
for r in cur.execute("select substr(content,1,200) from messages where role='user' and length(content)<200 and coalesce(active,1)=1 order by timestamp desc limit 12"):
    print("   ", repr(r[0]))
con.close()
