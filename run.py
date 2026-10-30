#!/usr/bin/env python3
"""Run one protocol once and print its statistics.

Examples:
    python run.py example.stop_and_wait --loss 0.2 --trace
    python run.py student.gbn --loss 0.1 --corrupt 0.1 --jitter 5 -n 500
    python run.py student.gbn --set TIMEOUT=60 --seed 3
    python run.py student.gbn --workload gaming --loss 0.1
    python run.py student.sr --arrival poisson --interval 20 --deadline 80 -n 300
"""
import argparse

from rdtsim import ChannelConfig
from rdtsim.cli import add_channel_args, add_workload_args, build_workload, run_once


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("protocol", help="module defining Sender and Receiver, e.g. student.gbn")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--trace", action="store_true", help="print every event")
    add_channel_args(p)
    add_workload_args(p)
    a = p.parse_args()

    channel = ChannelConfig(loss_prob=a.loss, corrupt_prob=a.corrupt, delay=a.delay, jitter=a.jitter)
    stats = run_once(a.protocol, channel, build_workload(a), seed=a.seed, trace=a.trace, settings=a.set)
    if a.trace:
        print()
    print(stats.summary())
    raise SystemExit(0 if stats.ok else 1)


if __name__ == "__main__":
    main()
