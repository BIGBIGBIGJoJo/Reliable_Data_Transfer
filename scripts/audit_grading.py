"""Audit every built-in channel/workload combination and documented thresholds.

Exit 1 means at least one grading policy failed; failures are preserved.
Continuous custom parameters and arbitrary seeds cannot be exhaustively tested.
"""
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output' / 'validation' / 'grading_audit'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    summary, scenarios = [], []
    for protocol in ('gbn', 'sr'):
        for workload in ('custom', 'bulk', 'streaming', 'gaming', 'chat'):
            policies = [('correctness', [], 3), ('overhead_3', ['--max-overhead', '3', '--seeds', '5'], 5)]
            if workload in ('streaming', 'gaming', 'chat'):
                policies.append(('late_5_percent', ['--max-late', '0.05'], 3))
            for policy, flags, seeds in policies:
                args = ['grade.py', 'student.' + protocol]
                if workload != 'custom':
                    args += ['--workload', workload]
                args += flags
                result = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True, timeout=60)
                log = f'{protocol}_{workload}_{policy}.txt'
                (OUT / log).write_text(result.stdout + result.stderr, encoding='utf-8')
                rows = []
                for line in result.stdout.splitlines():
                    match = re.match(r'^(.+?)\s+(PASS|FAIL)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)(?:\s+([\d.]+)%)?\s*(.*)$', line)
                    if match:
                        scenario, status, overhead, rate, p95, late, notes = match.groups()
                        rows.append(dict(protocol=protocol, workload=workload, policy=policy, seeds=seeds,
                                         scenario=scenario.strip(), result=status, overhead=overhead,
                                         throughput=rate, p95_latency=p95, late_percent=late or '', notes=notes))
                if len(rows) != 5 or result.returncode not in (0, 1):
                    raise RuntimeError(f'Incomplete grading output: {log}')
                scenarios.extend(rows)
                passed = sum(row['result'] == 'PASS' for row in rows)
                summary.append(dict(protocol=protocol, workload=workload, policy=policy, seeds=seeds,
                                    passed=passed, total=5, exit_code=result.returncode,
                                    command='python ' + ' '.join(args), log=log))
                print(f'{protocol:3} {workload:9} {policy:16} {passed}/5', flush=True)
    (OUT / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    with (OUT / 'scenarios.csv').open('w', newline='', encoding='utf-8') as file:
        writer = csv.DictWriter(file, fieldnames=list(scenarios[0]))
        writer.writeheader()
        writer.writerows(scenarios)
    return int(any(item['exit_code'] for item in summary))


if __name__ == '__main__':
    raise SystemExit(main())
