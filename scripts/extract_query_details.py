import sys
import re
from pathlib import Path

# pyrefly: ignore [missing-attribute]
sys.stdout.reconfigure(encoding='utf-8')

log_path = Path("C:/Users/HP 650 G9/.gemini/antigravity-ide/brain/f6fd135b-abab-46e3-a0a4-a85fda5bea3c/.system_generated/tasks/task-496.log")
lines = log_path.read_text(encoding="utf-8", errors="ignore").splitlines()

def analyze_query(sid, title):
    print("=" * 80)
    print(f"QUERY ANALYSIS: {title} ({sid})")
    print("=" * 80)

    in_sess = False
    step = 0
    buffer = []
    for line in lines:
        if sid in line:
            in_sess = True
        if in_sess:
            buffer.append(line)
            if "Session ended:" in line and sid in line:
                break

    # Look for action translations, note updates, failures, reasoning
    for l in buffer:
        cl = l.strip()
        if "Recorded step " in cl and sid in cl:
            print(f"\n[{cl}]")
        elif "Executing action:" in cl:
            print(f"  --> Action: {cl}")
        elif "Action failed:" in cl:
            print(f"  --> FAILED: {cl}")
        elif "update_note called with" in cl:
            print(f"  --> Note: {cl}")
        elif "Task stopped:" in cl or "Task ended with" in cl:
            print(f"  --> OUTCOME: {cl}")
        elif "Spoke to phone via TTS:" in cl:
            print(f"  --> TTS: {cl}")
        elif "AutoMobius: Instant baseline" in cl:
            print(f"  --> Baseline plan created")

analyze_query('3ff32752-62f0-42d3-b573-ce53c7e2b1f6', 'Daraz Shampoo 1')
analyze_query('ebb942ef-4154-4b89-b3a7-b192b36b8f7d', 'Daraz Decler Shampoo 2')
analyze_query('805e93b3-1466-4809-b64a-71862b8b775d', 'Email Timer 1')
analyze_query('f8eccaf2-e347-4989-b304-bf5518d2b46e', 'Email Scheduler 2')
analyze_query('216666bb-4610-4dc7-a064-ee02c595b66f', 'Alarm Edit 6:50')
analyze_query('1e4f9c18-5510-4fbd-b894-be1a67e76cc3', 'Top Software Houses Gujranwala')
