import sqlite3
import json
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

conn = sqlite3.connect("traces/data_engine.db")
cursor = conn.cursor()

# Get recent sessions
sessions = cursor.execute("""
    SELECT session_id, initial_goal, start_time, end_time, status, device_info 
    FROM sessions 
    ORDER BY start_time DESC 
    LIMIT 10
""").fetchall()

print(f"Total sessions: {len(sessions)}")
print("=" * 80)

for s in sessions:
    sid, goal, start_t, end_t, status, dev = s
    total_sec = (end_t - start_t) if (end_t and start_t) else 0
    short_goal = goal[:80].replace("\n", " ") if goal else "None"
    print(f"\nSESSION: {sid}")
    print(f"Goal: {short_goal}...")
    print(f"Status: {status} | Total Duration: {total_sec:.2f}s ({total_sec/60:.1f} mins)")
    
    # Query steps for this session
    steps = cursor.execute("""
        SELECT step_number, action_taken, last_execution_result, extra_metadata
        FROM steps
        WHERE session_id = ?
        ORDER BY step_number ASC
    """, (sid,)).fetchall()
    print(f"Step count: {len(steps)}")
    
    # Query traces for this session to see where time was spent
    traces = cursor.execute("""
        SELECT type, name, duration, status
        FROM traces
        WHERE session_id = ?
        ORDER BY timestamp ASC
    """, (sid,)).fetchall()
    
    # Group durations by type and name
    by_type = {}
    by_name = {}
    llm_durations = []
    
    for t_type, t_name, dur, t_status in traces:
        if dur is not None:
            by_type[t_type] = by_type.get(t_type, 0.0) + dur
            by_name[t_name] = by_name.get(t_name, 0.0) + dur
            if t_type in ("llm", "model", "operator", "planner", "checker") or "gemini" in str(t_name).lower() or "llm" in str(t_name).lower():
                llm_durations.append((t_name, dur))
    
    print("--- Time Breakdown by Trace Type ---")
    for tt, dur in sorted(by_type.items(), key=lambda x: x[1], reverse=True)[:6]:
        print(f"  {tt:<20}: {dur:.2f}s (avg per step: {dur/max(1, len(steps)):.2f}s)")
        
    print("--- Top Slowest Components / Spans ---")
    for tn, dur in sorted(by_name.items(), key=lambda x: x[1], reverse=True)[:6]:
        print(f"  {tn:<30}: {dur:.2f}s")
        
    if llm_durations:
        print("--- Sample LLM / Model Calls Duration ---")
        for m_name, dur in llm_durations[:6]:
            print(f"  {m_name}: {dur:.2f}s")
            
    print("-" * 60)
