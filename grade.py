#!/usr/bin/env python3
"""Run a protocol through a fixed battery of channel scenarios.

    python grade.py student.gbn
    python grade.py student.gbn --seeds 5 --max-overhead 3
    python grade.py student.gbn --workload gaming --max-late 0.05

Each scenario is run with several seeds; a scenario passes only if every
run delivers all messages correctly.  Overhead (data packets per message)
is reported so you can spot protocols that "pass" by retransmitting wildly,
and can optionally be capped with --max-overhead.
"""
import argparse

from rdtsim import ChannelConfig
from rdtsim.cli import add_workload_args, build_workload, run_once

SCENARIOS = [
    # Like the Kurose-Ross emulator, the channel is FIFO: no reordering.
    ("perfect channel",         ChannelConfig(0.00, 0.00, 10, 0)),
    ("loss 10%",                ChannelConfig(0.10, 0.00, 10, 0)),
    ("corruption 10%",          ChannelConfig(0.00, 0.10, 10, 0)),
    ("loss 20% + corrupt 20%",  ChannelConfig(0.20, 0.20, 10, 0)),
    ("stress: loss 40%",        ChannelConfig(0.40, 0.10, 10, 0)),
]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("protocol")
    p.add_argument("--seeds", type=int, default=3)
    p.add_argument("--max-overhead", type=float, default=None,
                   help="fail a scenario if mean overhead exceeds this")
    p.add_argument("--max-late", type=float, default=None,
                   help="fail a scenario if the fraction of late deliveries exceeds this "
                        "(only meaningful with a workload that has a deadline)")
    add_workload_args(p)
    a = p.parse_args()

    wl = build_workload(a)
    print(f"grading {a.protocol}: workload '{wl.name}' ({wl.num_messages} messages, "
          f"{wl.arrival} arrivals), {a.seeds} seeds per scenario\n")
    has_deadline = wl.deadline is not None
    late_hdr = f"{'late%':>8}" if has_deadline else ""
    print(f"{'scenario':<28}{'result':>8}{'overhead':>10}{'throughput':>12}{'p95 lat':>10}{late_hdr}   notes")
    print("-" * (78 + len(late_hdr)))
    all_ok = True
    for name, channel in SCENARIOS:
        runs, notes = [], []
        for seed in range(a.seeds):
            try:
                r = run_once(a.protocol, channel, wl, seed=seed, settings=a.set)
            except Exception as e:                      # student code crashed
                notes.append(f"seed {seed}: {type(e).__name__}: {e}")
                continue
            runs.append(r)
            if not r.ok:
                notes.append(f"seed {seed}: {r.errors[0]}")
        mean = lambda f: sum(f(r) for r in runs) / len(runs) if runs else float("nan")
        overhead, throughput, p95, late = (mean(lambda r: r.overhead), mean(lambda r: r.throughput),
                                           mean(lambda r: r.p95_latency), mean(lambda r: r.late_fraction))
        ok = len(runs) == a.seeds and all(r.ok for r in runs)
        if ok and a.max_overhead is not None and overhead > a.max_overhead:
            ok = False
            notes.append(f"overhead {overhead:.2f} > {a.max_overhead}")
        if ok and a.max_late is not None and has_deadline and late > a.max_late:
            ok = False
            notes.append(f"late fraction {late:.3f} > {a.max_late}")
        all_ok &= ok
        late_col = f"{100 * late:>7.1f}%" if has_deadline else ""
        print(f"{name:<28}{'PASS' if ok else 'FAIL':>8}{overhead:>10.2f}{throughput:>12.4f}"
              f"{p95:>10.1f}{late_col}   {notes[0] if notes else ''}")
        for n in notes[1:]:
            print(f"{'':<{68 + len(late_col)}}   {n}")
    print("\n" + ("ALL SCENARIOS PASSED" if all_ok else "SOME SCENARIOS FAILED"))
    raise SystemExit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
