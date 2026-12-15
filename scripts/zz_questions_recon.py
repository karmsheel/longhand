import sys, os, re, collections, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from longhand.store import Store
from longhand.scaffold import operator_text, is_game_session

db = sys.argv[1] if len(sys.argv) > 1 else None
with Store(db) as st:
    sessions = st.sessions()

rows = []
for s in sessions:
    if is_game_session(s):
        continue
    for m in s.messages:
        if m.role == "user":
            t = operator_text(m.content)
            if t:
                rows.append((s.when.strftime("%Y-%m-%d %H:%M"), s.id, s.title or "", s.cwd or "", t))

print("human turns:", len(rows))
month = collections.Counter(r[0][:7] for r in rows)
print("turns by month:", dict(sorted(month.items())))
sess_month = collections.Counter()
for s in sessions:
    if not is_game_session(s):
        sess_month[s.when.strftime("%Y-%m")] += 1
print("sessions by month:", dict(sorted(sess_month.items())))
repo = collections.Counter()
for s in sessions:
    if is_game_session(s) or not s.cwd: continue
    name = s.cwd.replace("\\","/").rstrip("/").split("/")[-1]
    repo[name] += 1
print("sessions by cwd:", repo.most_common(12))
print("longest human turns:")
for r in sorted(rows, key=lambda r: -len(r[4]))[:8]:
    print("  ", r[0], len(r[4]), repr(r[4][:100]))
print("\nmost common short human turns:")
c = collections.Counter(r[4].strip().lower() for r in rows if len(r[4]) < 60)
for k, v in c.most_common(25):
    print("  ", v, repr(k))
# words
words = collections.Counter()
for r in rows:
    for w in re.findall(r"[a-zA-Z]{4,}", r[4].lower()):
        words[w] += 1
print("\ntop words:", words.most_common(40))
with open(os.path.join(os.path.dirname(__file__), "..", "corpus", "human_turns.jsonl"), "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps({"at": r[0], "session": r[1], "title": r[2], "cwd": r[3], "text": r[4]}, ensure_ascii=False) + "\n")
print("wrote human_turns.jsonl")
