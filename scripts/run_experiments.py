"""Run Experiments 1-4 and retain their tables and plots.

Usage from the project folder: python scripts/run_experiments.py
Run one sweep only: python scripts/run_experiments.py --only exp4_timeout
The supplied evaluate.py does the simulation and averaging unchanged.
"""
import argparse
import csv
import os
from pathlib import Path
import platform
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output" / "experiments"
PROTOCOLS = ["example.stop_and_wait", "student.gbn", "student.sr"]
EXPERIMENTS = [
    ("exp1_loss", "loss", 15, PROTOCOLS,
     ["--workload", "bulk", "--loss-sweep", "0", "0.05", "0.1", "0.2", "0.3"]),
    ("exp2_window", "window", 11, PROTOCOLS,
     ["--workload", "bulk", "--sweep-window", "2", "4", "8", "16", "32", "--loss", "0.1"]),
    ("exp3_workload", "workload", 12, PROTOCOLS,
     ["--workload-sweep", "bulk", "streaming", "gaming", "chat", "--loss", "0.1"]),
    ("exp4_timeout", "timeout", 14, PROTOCOLS[1:],
     ["--workload", "bulk", "--sweep-set", "TIMEOUT", "15", "20", "25", "30", "40", "60", "80", "--loss", "0.1"]),
]
ROW = re.compile(
    r"^(example\.stop_and_wait|student\.gbn|student\.sr)(?: \(N=1\))?\s+"
    r"(\S+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+"
    r"([\d.]+)\s+([\d.]+)\s+(\d+)/(\d+)\s*$"
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=[experiment[0] for experiment in EXPERIMENTS],
                        help="run one experiment without repeating the others")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, MPLBACKEND="Agg")
    commands = []
    for name, axis, expected_rows, protocols, sweep_args in EXPERIMENTS:
        command = [sys.executable, "evaluate.py"] + protocols + sweep_args + [
            "-n", "500", "--seeds", "10", "--plot", "--out",
            "output/experiments/" + name + ".png",
        ]
        commands.append("python " + " ".join(command[1:]))
        if args.only is not None and name != args.only:
            continue
        result = subprocess.run(command, cwd=ROOT, env=env, text=True,
                                capture_output=True, check=True)
        (OUT / (name + ".txt")).write_text(result.stdout, encoding="utf-8")
        rows = []
        for line in result.stdout.splitlines():
            match = ROW.match(line)
            if match:
                values = list(match.groups())
                if values[-2:] != ["10", "10"]:
                    raise RuntimeError("Incomplete experiment run: " + line)
                rows.append(values)
        if len(rows) != expected_rows:
            raise RuntimeError("Unexpected table format in " + name)
        with (OUT / (name + ".csv")).open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["protocol", axis, "throughput", "overhead", "p50_latency",
                             "p95_latency", "late_percent", "backlog", "ok", "runs"])
            writer.writerows(rows)
        print("{}: {} configurations, all 10/10 correct".format(name, len(rows)), flush=True)
    (OUT / "commands.txt").write_text("\n\n".join(commands) + "\n", encoding="utf-8")
    import matplotlib
    (OUT / "environment.txt").write_text(
        "Python " + platform.python_version() + "\nmatplotlib " + matplotlib.__version__
        + "\n500 messages per run; seeds 0 through 9.\n"
        + "CSV values preserve the supplied evaluator's displayed rounding.\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
