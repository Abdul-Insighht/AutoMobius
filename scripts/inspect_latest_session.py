import sqlite3
import sys

sys.stdout.reconfigure(encoding='utf-8')
conn = sqlite3.connect(r'traces\data_engine.db')
c = conn.cursor()

c.execute("SELECT session_id, initial_goal, status FROM sessions ORDER BY rowid DESC LIMIT 3")
for s in c.fetchall():
    print(f"\n================ SESSION {s[0]} ({s[2]}) ================")
    print("Goal:", s[1][:120])
    c.execute("SELECT step_number, action_taken, summary, operator_raw_thinking FROM steps WHERE session_id=? ORDER BY step_number", (s[0],))
    steps = c.fetchall()
    print(f"Total steps: {len(steps)}")
    for step in steps:
        act = step[1] or ""
        sum_txt = step[2] or ""
        think = (step[3] or "")[:150]
        print(f"  Step {step[0]}: act={act[:60]} | sum={sum_txt[:60]}")
        if "home" in act.lower() or "chrome" in act.lower() or "edenrobe" in think.lower():
            print(f"    Thinking: {think}...")
