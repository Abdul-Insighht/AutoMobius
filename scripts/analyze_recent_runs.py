import re
import sys
from pathlib import Path

# Force UTF-8 output
# pyrefly: ignore [missing-attribute]
sys.stdout.reconfigure(encoding='utf-8')

log_path = Path("C:/Users/HP 650 G9/.gemini/antigravity-ide/brain/f6fd135b-abab-46e3-a0a4-a85fda5bea3c/.system_generated/tasks/task-496.log")
if not log_path.exists():
    print("Log file not found!")
    sys.exit(1)

log_text = log_path.read_text(encoding="utf-8", errors="ignore")

target_sessions = [
    ("3ff32752-62f0-42d3-b573-ce53c7e2b1f6", "1. Daraz Dandruff Shampoo"),
    ("ebb942ef-4154-4b89-b3a7-b192b36b8f7d", "2. Daraz Decler Medicated Shampoo"),
    ("805e93b3-1466-4809-b64a-71862b8b775d", "3. Email Timer 12pm"),
    ("f8eccaf2-e347-4989-b304-bf5518d2b46e", "4. Email Scheduler 12pm"),
    ("2d7fbc5c-6f37-4fa3-9a98-ab74a388e801", "5. Delete all alarms except 5:10am (Run 1)"),
    ("82d2ba28-a045-443d-83d0-d71954d5c5f6", "6. Delete all alarms except 5:10am (Run 2)"),
    ("216666bb-4610-4dc7-a064-ee02c595b66f", "7. Edit 6:50 pm alarm to 6:30"),
    ("1e4f9c18-5510-4fbd-b894-be1a67e76cc3", "8. Top Software Houses Gujranwala"),
    ("20910523-cf24-4189-8fa3-a8afdcf0e3e6", "9. Screenshot Gallery Crop & WhatsApp"),
]

lines = log_text.splitlines()

for sid, title in target_sessions:
    print("=" * 80)
    print(f"SESSION: {title}")
    print(f"ID: {sid}")
    print("=" * 80)

    # Find boundaries
    start_idx = None
    end_idx = None
    for idx, line in enumerate(lines):
        if sid in line and start_idx is None:
            start_idx = max(0, idx - 5)
        if start_idx is not None and sid in line and ("Session ended:" in line or "Received stop_task" in line):
            end_idx = idx + 10

    if start_idx is None:
        print("  Session not found in log!")
        continue

    if end_idx is None:
        end_idx = min(len(lines), start_idx + 300)

    session_lines = lines[start_idx:end_idx]
    
    # Filter key events
    step_num = 0
    for line in session_lines:
        clean = line.strip()
        if "Recorded step" in clean:
            print(f"\n  >>> {clean}")
        elif "Executing action:" in clean:
            print(f"      [ACTION] {clean}")
        elif "Action failed" in clean or "Failed to" in clean:
            print(f"      [FAILED] {clean}")
        elif "Operator requested tool:" in clean:
            print(f"      [TOOL] {clean}")
        elif "update_note called" in clean:
            print(f"      [NOTE] {clean}")
        elif "Spoke to phone via TTS:" in clean:
            print(f"      [TTS] {clean}")
        elif "Task ended with" in clean or "Task stopped:" in clean or "Task completed" in clean:
            print(f"      [STATUS] {clean}")
        elif "LLM usage for session" in clean:
            print(f"      [LLM STATS] {clean}")
        elif "IntentClassifier:" in clean:
            print(f"      [INTENT] {clean}")
        elif "GoalEnricher:" in clean:
            print(f"      [ENRICHER] {clean}")

    print("\n" + "-" * 80 + "\n")
