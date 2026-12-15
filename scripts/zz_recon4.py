import sqlite3, os, collections
DB = os.path.expanduser(r"~/AppData/Local/hermes/state.db")
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
cur = con.cursor()
print("session sources:")
for r in cur.execute("select source, count(*) from sessions group by 1 order by 2 desc"):
    print("  ", r)
print("\ntop session titles:")
for r in cur.execute("select title, count(*) from sessions group by 1 order by 2 desc limit 20"):
    print("  ", r)
print("\nsessions whose first user msg starts with 'You are Boby' or 'You are Joe-bot':")
bot = cur.execute("""select count(distinct s.id) from sessions s join messages m on m.session_id=s.id
 where m.role='user' and (m.content like 'You are Boby%' or m.content like 'You are Joe-bot%')""").fetchone()[0]
print("  bot sessions:", bot, "of", cur.execute("select count(*) from sessions").fetchone()[0])
print("\ntitles of bot sessions:")
for r in cur.execute("""select s.title, count(*) from sessions s join messages m on m.session_id=s.id
 where m.role='user' and (m.content like 'You are Boby%' or m.content like 'You are Joe-bot%') group by 1 order by 2 desc limit 10"""):
    print("  ", r)
print("\nsources of bot sessions:")
for r in cur.execute("""select s.source, s.model, count(distinct s.id) from sessions s join messages m on m.session_id=s.id
 where m.role='user' and (m.content like 'You are Boby%' or m.content like 'You are Joe-bot%') group by 1,2 order by 3 desc limit 10"""):
    print("  ", r)
con.close()
