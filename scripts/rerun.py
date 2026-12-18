import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from longhand.bench import run

run(['record'], 'runs/rerun_record.jsonl', concurrency=1, only=['repeated_request', 'no_human_turns'])
run(['retrieval'], 'runs/rerun_ret.jsonl', concurrency=2, only=['fewest_month'])
print("done")
