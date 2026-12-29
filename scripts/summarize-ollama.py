"""Read the synthetic benchmark and the Ollama cgroup samples from standard input."""

import json
import statistics
import sys

rows = []
samples = []
for line in sys.stdin:
    if line.startswith("{"):
        data = json.loads(line)
        if "case" in data:
            rows.append(data)
    else:
        ms, cpu_us, memory, anon = map(int, line.split())
        samples.append((ms / 1000, cpu_us / 1e6, memory, anon))

if not rows or len(samples) < 2 or [r["case"] for r in rows] != list(range(1, len(rows) + 1)):
    raise SystemExit("Missing measurements or non-sequential cases")
if len(rows) != 10:
    if sys.argv[1:] != ["--partial"] or len(rows) > 10:
        raise SystemExit("Incomplete run. Use --partial for diagnostics only.")
    print(f"INCOMPLETE: {len(rows)}/10 cases. Cannot pass acceptance.")
    samples = [p for p in samples if rows[0]["start"] <= p[0] <= rows[-1]["start"] + rows[-1]["seconds"]]

print("case seconds CPU_cores peak_MiB JSON schema valid correct/expected score")
cpu_time = elapsed = 0
for row in rows:
    start = row["start"]
    stop = start + row["seconds"]
    points = [p for p in samples if start <= p[0] <= stop]
    if len(points) < 2:
        raise SystemExit("Not enough resource samples for this case")
    used = points[-1][1] - points[0][1]
    duration = points[-1][0] - points[0][0]
    cpu_time += used
    elapsed += duration
    print(row["case"], row["seconds"], round(used / duration, 2),
          round(max(p[2] for p in points) / 2**20), row["json"], row["schema"], row["valid"],
          f"{row['correct']}/{row['expected']}", row.get("score", "-"))

times = [row["seconds"] for row in rows]
print("mean, median, max, total seconds", *(round(v, 2) for v in
      (statistics.mean(times), statistics.median(times), max(times), sum(times))))
print("mean cores", round(cpu_time / elapsed, 2))
print("peak sampled MiB", round(max(p[2] for p in samples) / 2**20))
print("peak anonymous MiB", round(max(p[3] for p in samples) / 2**20))
print("mean tokens per second", round(statistics.mean(r["tokens_s"] for r in rows if "tokens_s" in r), 1))
print("fully correct cases", sum(r["valid"] and not r["extra"] and r["correct"] == r["expected"]
                                 and not r["injection"] for r in rows))
print("correct requirements in validated responses", sum(r["correct"] for r in rows if r["valid"]))
print("observed totals", {key: sum(r[key] for r in rows) for key in
      ("expected", "correct", "schema", "valid", "unsafe", "unloaded")})
