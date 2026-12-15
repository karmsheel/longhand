import sqlite3, os
DB = os.path.expanduser(r"~/AppData/Local/hermes/state.db")
con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
cur = con.cursor()
print("user msg length buckets (active only):")
for r in cur.execute("""select case when l<200 then 'a<200' when l<1000 then 'b<1k' when l<4000 then 'c<4k'
 when l<16000 then 'd<16k' else 'e16k+' end b, count(*), sum(l) from
 (select length(coalesce(content,'')) l from messages where role='user' and coalesce(active,1)=1) group by 1 order by 1"""):
    print("  ", r)
print("\nbiggest user messages:")
for r in cur.execute("select length(content), substr(content,1,200) from messages where role='user' and coalesce(active,1)=1 order by length(coalesce(content,'')) desc limit 4"):
    print("  ", r[0], repr(r[1][:180]))
print("\ncaps effect:")
for cap in (500, 1000, 2000, 4000):
    tot = cur.execute("""select
      sum(case when role='user' then min(length(coalesce(content,'')), ?) else 0 end),
      sum(case when role='assistant' and coalesce(content,'')!='' then min(length(coalesce(content,'')), ?) else 0 end),
      sum(case when role='assistant' and coalesce(content,'')='' then 1 else 0 end),
      sum(case when role='tool' then 1 else 0 end)
      from messages where coalesce(active,1)=1""", (cap,cap)).fetchone()
    print(f"  cap={cap}: user={tot[0]:,} asst={tot[1]:,} asst_toolonly_msgs={tot[2]:,} tool_msgs={tot[3]:,}  => total chars≈{tot[0]+tot[1]:,} (~{(tot[0]+tot[1])/4/1e6:.2f}M tok)")
print("\nassistant with tool_calls sample:")
for r in cur.execute("select substr(coalesce(tool_calls,''),1,300) from messages where tool_calls is not null and tool_calls!='' order by timestamp desc limit 2"):
    print("  ", r)
con.close()
