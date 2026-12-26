import sqlite3
import json
import statistics
import sys

sys.stdout.reconfigure(encoding='utf-8')

conn = sqlite3.connect("traces/data_engine.db")
cursor = conn.cursor()

# 1. Overall stats for recent 15 sessions
sessions = cursor.execute("""
    SELECT session_id, initial_goal, start_time, end_time, status 
    FROM sessions 
    WHERE start_time IS NOT NULL AND end_time IS NOT NULL AND end_time > start_time
    ORDER BY start_time DESC 
    LIMIT 15
""").fetchall()

print("=" * 80)
print("RECENT 15 SESSIONS LATENCY AUDIT")
print("=" * 80)

total_durations = []
operator_latencies = []
action_latencies = []
validator_latencies = []
compression_latencies = []

session_summaries = []

for s in sessions:
    sid, goal, st, et, status = s
    dur = et - st
    total_durations.append(dur)
    
    # Steps count
    step_cnt = cursor.execute("SELECT COUNT(*) FROM steps WHERE session_id = ?", (sid,)).fetchone()[0]
    
    # Operator trace durations
    op_durs = [r[0] for r in cursor.execute("""
        SELECT duration FROM traces 
        WHERE session_id = ? AND name = 'operator' AND duration IS NOT NULL
    """, (sid,)).fetchall()]
    
    # Action trace durations
    act_durs = [r[0] for r in cursor.execute("""
        SELECT duration FROM traces 
        WHERE session_id = ? AND type = 'action' AND duration IS NOT NULL
    """, (sid,)).fetchall()]
    
    # Validator trace durations
    val_durs = [r[0] for r in cursor.execute("""
        SELECT duration FROM traces 
        WHERE session_id = ? AND name = 'validator' AND duration IS NOT NULL
    """, (sid,)).fetchall()]

    # Compress history trace durations
    comp_durs = [r[0] for r in cursor.execute("""
        SELECT duration FROM traces 
        WHERE session_id = ? AND name = 'compress_history' AND duration IS NOT NULL
    """, (sid,)).fetchall()]

    operator_latencies.extend(op_durs)
    action_latencies.extend(act_durs)
    validator_latencies.extend(val_durs)
    compression_latencies.extend(comp_durs)
    
    avg_op = statistics.mean(op_durs) if op_durs else 0
    avg_act = statistics.mean(act_durs) if act_durs else 0
    total_comp = sum(comp_durs) if comp_durs else 0
    
    clean_goal = (goal or "")[:50].replace("\n", " ")
    session_summaries.append({
        "sid": sid[:8],
        "goal": clean_goal,
        "steps": step_cnt,
        "total_s": round(dur, 1),
        "avg_op_s": round(avg_op, 2),
        "total_comp_s": round(total_comp, 1),
        "status": status
    })

print(f"{'Session':<10} | {'Steps':<5} | {'Total Time':<10} | {'Avg LLM (Op)':<12} | {'History Comp':<12} | Goal")
print("-" * 80)
for sm in session_summaries:
    print(f"{sm['sid']:<10} | {sm['steps']:<5} | {str(sm['total_s'])+'s':<10} | {str(sm['avg_op_s'])+'s':<12} | {str(sm['total_comp_s'])+'s':<12} | {sm['goal']}")

print("\n" + "=" * 80)
print("AGGREGATE LATENCY BENCHMARKS (Across Recent Sessions)")
print("=" * 80)

def print_stats(name, values):
    if not values:
        print(f"{name}: No data")
        return
    print(f"[{name}] (Count: {len(values)})")
    print(f"  Min   : {min(values):.2f}s")
    print(f"  Avg   : {statistics.mean(values):.2f}s")
    print(f"  Median: {statistics.median(values):.2f}s")
    print(f"  P90   : {sorted(values)[int(len(values)*0.9)]:.2f}s")
    print(f"  Max   : {max(values):.2f}s")

print_stats("1. Operator LLM Decision Time (per step)", operator_latencies)
print_stats("2. Physical Action Execution Time (tap/swipe/type on phone)", action_latencies)
print_stats("3. Validator / Checker Verification Time (when invoked)", validator_latencies)
print_stats("4. History Compression Time (when triggered)", compression_latencies)
print_stats("5. Total End-to-End Task Duration", total_durations)
