import os, re, sys, json, collections
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from longhand.tiers import apply
from longhand.store import Store
from longhand import corpus as C
from datetime import datetime

tier = sys.argv[1] if len(sys.argv) > 1 else "voice"
out = os.path.join(os.path.dirname(__file__), "..", "corpus", f"{tier}.txt")
kw = apply(tier)
with Store() as st:
    sessions = st.sessions()
c = C.build(sessions, **kw)
open(out, "w", encoding="utf-8", newline="\n").write(c.text)
print(json.dumps(c.stats, indent=1))

# --- gold computations over the corpus text ---
heads = re.findall(r"(?m)^# Session (\S+) (\S+) · (.*?) · (\S+)$", c.text)
print("\nsessions in corpus:", len(heads), "first:", heads[0][0], "last:", heads[0][3][:0], heads[-1][0])
bymonth = collections.Counter(h[0][:7] for h in heads)
print("by month:", dict(sorted(bymonth.items())))
ds = sorted({h[0] for h in heads})
print("first date:", ds[0], "last date:", ds[-1])
gaps = []
for a, b in zip(ds, ds[1:]):
    d = (datetime.fromisoformat(b) - datetime.fromisoformat(a)).days
    gaps.append((d, a, b))
print("longest gaps:", sorted(gaps, reverse=True)[:5])

hs = [l[3:].strip() for l in c.text.splitlines() if l.startswith("H: ")]
print("\nhuman turns:", len(hs))
norm = collections.Counter(re.sub(r"\s+", " ", h.lower()) for h in hs if 20 < len(h) < 300)
print("top repeated human turns:")
for k, v in norm.most_common(6):
    print(f"  {v}x :: {k[:120]}")
print("short 'hey' family:", sum(1 for h in hs if h.lower().strip() in {"hey","hi","yo","hey there","heya","hey franky"}))
print("sessions with >=1 human turn:", len({h for h in []}) or "n/a")
# sessions with no H line
blocks = c.text.split("# Session ")[1:]
no_h = [b.splitlines()[0] for b in blocks if "\nH: " not in b]
print("transcripts with no human turn:", len(no_h))
# total unique tools
tools = collections.Counter()
for l in c.text.splitlines():
    if l.startswith("~ "):
        tools[l[2:].split(":")[0].strip()] += 1
print("tool diary lines:", sum(tools.values()), "top:", tools.most_common(8))
print("\nchars:", len(c.text), "est tokens:", int(len(c.text)/3.7))
