import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from longhand import prompts
from longhand.bench import _parse_json, grade, ROOT
from longhand.questions import build_questions
from longhand.savant import Savant

ROOT_DIR = ROOT
text = open(os.path.join(ROOT_DIR, "corpus", "record.txt"), encoding="utf-8").read()
q = {x.id: x for x in build_questions(text)}["no_human_turns"]
print("asking:", q.id, flush=True)
c = Savant(timeout=2400)
rep = c.chat(prompts.TRANSCRIPT_KEY, prompts.full_user(text, q.prompt), max_tokens=24000, retries=1)
parsed, _ = _parse_json(rep.text)
ans = str(parsed.get("answer", ""))
passed, detail = grade({"qid": q.id, "kind": q.kind}, ans, text, {q.id: q})
row = {"mode": "record", "qid": q.id, "input_chars": len(text), "kind": q.kind, "gold": q.gold_text,
       "passed": passed, "detail": detail, "answer": ans[:1200], "citations": parsed.get("citations") or [],
       "confidence": parsed.get("confidence"), "how": str(parsed.get("how", ""))[:300],
       "json_ok": True, "usage": rep.usage, "seconds": rep.seconds, "finish": rep.finish_reason}
open(os.path.join(ROOT_DIR, "runs", "retry_no_human_24k.jsonl"), "w", encoding="utf-8").write(json.dumps(row) + "\n")
print("RESULT", passed, detail, rep.seconds, rep.usage, flush=True)
