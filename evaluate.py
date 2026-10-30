#!/usr/bin/env python3
"""Compare protocols across a sweep (averaged over seeds).

Sweep modes (pick one):
    --loss-sweep      vary the loss probability            (default)
    --corrupt-sweep   vary the corruption probability
    --sweep-window    vary the protocol's window size N
    --sweep-set       vary any protocol class attribute, e.g. TIMEOUT
    --workload-sweep  vary the application scenario

Examples:
    python evaluate.py example.stop_and_wait student.gbn student.sr
    python evaluate.py student.gbn student.sr --loss-sweep 0 0.1 0.2 0.3 0.4 --jitter 15
    python evaluate.py student.gbn --sweep-window 2 4 8 16 32 --loss 0.1
    python evaluate.py example.stop_and_wait student.sr --workload-sweep bulk streaming gaming chat --loss 0.1
    python evaluate.py student.gbn student.sr --workload gaming --loss-sweep 0 0.1 0.2 --plot
    python evaluate.py student.gbn student.sr --sweep-set TIMEOUT 15 20 30 40 80 --loss 0.1
    python evaluate.py student.gbn student.sr --corrupt-sweep 0 0.1 0.2 0.3 --plot --out corrupt.png
"""
import argparse
import statistics
from dataclasses import replace

from rdtsim import WORKLOADS, ChannelConfig
from rdtsim.cli import (add_channel_args, add_workload_args, build_workload, load_protocol,
                        run_once, workload_overrides)

COLUMNS = [  # (header, width, extractor, format)
    ("throughput", 11, lambda r: r.throughput, "{:.4f}"),
    ("overhead", 9, lambda r: r.overhead, "{:.2f}"),
    ("p50 lat", 9, lambda r: r.p50_latency, "{:.1f}"),
    ("p95 lat", 9, lambda r: r.p95_latency, "{:.1f}"),
    ("late%", 7, lambda r: 100 * r.late_fraction, "{:.1f}"),
    ("backlog", 8, lambda r: r.max_backlog, "{:.0f}"),
]


def average(protocol, channel, workload, seeds, settings):
    runs = [run_once(protocol, channel, workload, seed=s, settings=settings) for s in range(seeds)]
    row = {h: statistics.mean(f(r) for r in runs) for h, _, f, _ in COLUMNS}
    row["ok"] = sum(r.ok for r in runs)
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("protocols", nargs="+")
    p.add_argument("--loss-sweep", type=float, nargs="+", default=[0.0, 0.05, 0.1, 0.2, 0.3],
                   help="loss probabilities to test (overrides --loss)")
    p.add_argument("--corrupt-sweep", type=float, nargs="+",
                   help="corruption probabilities to test at the given --loss (overrides --corrupt)")
    p.add_argument("--sweep-window", type=int, nargs="+",
                   help="sweep the window size N at the given --loss")
    p.add_argument("--sweep-set", nargs="+", metavar=("NAME", "VALUE"),
                   help="sweep a protocol class attribute at the given --loss, "
                        "e.g. --sweep-set TIMEOUT 20 40 80")
    p.add_argument("--workload-sweep", nargs="+", metavar="NAME",
                   help=f"sweep application scenarios at the given --loss: {', '.join(WORKLOADS)}")
    p.add_argument("--seeds", type=int, default=5, help="runs per configuration")
    p.add_argument("--plot", action="store_true", help="also draw a matplotlib chart")
    p.add_argument("--out", default="evaluation.png", help="file name for --plot (default evaluation.png)")
    add_channel_args(p)
    add_workload_args(p)
    a = p.parse_args()

    base_channel = ChannelConfig(a.loss, a.corrupt, a.delay, a.jitter)
    base_workload = build_workload(a)

    if a.sweep_window:                                  # the common case of --sweep-set
        a.sweep_set = ["N"] + [str(n) for n in a.sweep_window]

    # Each config: (x label, channel, workload, settings)
    if a.sweep_set:
        if len(a.sweep_set) < 2:
            raise SystemExit("--sweep-set expects a NAME followed by one or more values")
        name, values = a.sweep_set[0], a.sweep_set[1:]
        xlabel = "window N" if name == "N" else name
        configs = [(_number(v), base_channel, base_workload, (a.set or []) + [f"{name}={v}"])
                   for v in values]
    elif a.corrupt_sweep:
        xlabel, configs = "corrupt", [
            (c, replace(base_channel, corrupt_prob=c), base_workload, a.set) for c in a.corrupt_sweep]
    elif a.sweep_window:
        xlabel, configs = "window N", [
            (n, base_channel, base_workload, (a.set or []) + [f"N={n}"]) for n in a.sweep_window]
    elif a.workload_sweep:
        for name in a.workload_sweep:
            if name not in WORKLOADS:
                raise SystemExit(f"unknown workload {name!r}; choose from {', '.join(WORKLOADS)}")
        overrides = workload_overrides(a)          # e.g. -n 50 applies to every preset
        xlabel, configs = "workload", [
            (name, base_channel, replace(WORKLOADS[name], **overrides), a.set)
            for name in a.workload_sweep]
    else:
        xlabel, configs = "loss", [
            (l, replace(base_channel, loss_prob=l), base_workload, a.set) for l in a.loss_sweep]

    print(f"channel: loss={a.loss} corrupt={a.corrupt} delay={a.delay} jitter={a.jitter}   "
          f"workload: {'(swept)' if a.workload_sweep else base_workload.name}   seeds: {a.seeds}\n")
    pw = max(26, max(len(p) for p in a.protocols) + 9)   # room for a " (fixed)" label
    header = f"{'protocol':<{pw}}{xlabel:>10}" + "".join(f"{h:>{w}}" for h, w, _, _ in COLUMNS) + f"{'ok':>7}"
    print(header)
    print("-" * len(header))
    results, fixed = {}, set()
    for proto in a.protocols:
        if a.sweep_set and not any(hasattr(cls, a.sweep_set[0]) for cls in load_protocol(proto)):
            # Nothing to sweep (e.g. stop-and-wait has no window N): run it
            # once and show it as a constant baseline across the sweep.
            label = f"{proto} (N=1)" if a.sweep_set[0] == "N" else f"{proto} (fixed)"
            r = average(proto, base_channel, base_workload, a.seeds, a.set)
            results[label] = [r] * len(configs)
            fixed.add(label)
            cells = "".join(f"{fmt.format(r[h]):>{w}}" for h, w, _, fmt in COLUMNS)
            print(f"{label:<{pw}}{'any':>10}{cells}{r['ok']:>4}/{a.seeds}\n")
            continue
        results[proto] = []
        for x, channel, workload, settings in configs:
            r = average(proto, channel, workload, a.seeds, settings)
            results[proto].append(r)
            cells = "".join(f"{fmt.format(r[h]):>{w}}" for h, w, _, fmt in COLUMNS)
            xs = f"{x:g}" if isinstance(x, (int, float)) else str(x)
            print(f"{proto:<{pw}}{xs:>10}{cells}{r['ok']:>4}/{a.seeds}")
        print()

    if a.plot:
        try:
            import matplotlib.pyplot as plt
        except ImportError:
            raise SystemExit("matplotlib is not installed: pip install matplotlib")
        xs = [c[0] for c in configs]
        panels = [("throughput", "throughput (msgs / time unit)"),
                  ("overhead", "overhead (data packets / message)"), ("p95 lat", "p95 latency")]
        if any(c[2].deadline is not None for c in configs):
            panels.append(("late%", "late deliveries (%)"))
        fig, axes = plt.subplots(1, len(panels), figsize=(5.5 * len(panels), 4))
        for ax, (key, label) in zip(axes, panels):
            for proto, rs in results.items():
                style = dict(linestyle="--", marker=None) if proto in fixed else dict(marker="o")
                ax.plot(range(len(xs)) if a.workload_sweep else xs, [r[key] for r in rs],
                        label=proto, **style)
            if a.workload_sweep:
                ax.set_xticks(range(len(xs)), xs)
            ax.set_xlabel(xlabel); ax.set_ylabel(label); ax.grid(alpha=.3)
        axes[0].legend()
        fig.tight_layout()
        fig.savefig(a.out, dpi=130)
        print(f"saved {a.out}")


def _number(text):
    """'40' -> 40, '0.5' -> 0.5, anything else unchanged (for the x axis)."""
    for kind in (int, float):
        try:
            return kind(text)
        except ValueError:
            pass
    return text


if __name__ == "__main__":
    main()
