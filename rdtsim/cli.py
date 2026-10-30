"""Shared helpers for the command-line scripts."""
import importlib
from typing import List, Tuple, Type

from dataclasses import replace

from rdtsim import WORKLOADS, ChannelConfig, Receiver, Sender, Simulator, Stats, Workload


def load_protocol(path: str) -> Tuple[Type[Sender], Type[Receiver]]:
    """Import a protocol module and return its Sender/Receiver classes.

    Accepts either a module name ('student.gbn') or a file path
    ('student/gbn.py'); both refer to the file student/gbn.py.
    """
    name = path.strip()
    if name.endswith(".py"):
        name = name[:-3]
    name = name.replace("\\", "/").lstrip("./").replace("/", ".")
    try:
        mod = importlib.import_module(name)
    except ModuleNotFoundError as e:
        raise SystemExit(f"cannot import {path!r} ({e}); run this from the folder that "
                         f"contains student/, example/ and rdtsim/")
    try:
        return mod.Sender, mod.Receiver
    except AttributeError:
        raise SystemExit(f"{path} must define classes named Sender and Receiver")


def apply_settings(classes, settings: List[str]) -> None:
    """Apply '--set NAME=VALUE' overrides to class attributes (e.g. N=16).

    This mutates the classes it is given; run_once passes throwaway
    subclasses so the protocol module itself is never changed."""
    for item in settings or []:
        if "=" not in item:
            raise SystemExit(f"--set expects NAME=VALUE, got {item!r}")
        name, raw = item.split("=", 1)
        try:
            value = int(raw)
        except ValueError:
            try:
                value = float(raw)
            except ValueError:
                value = raw
        hit = False
        for cls in classes:
            if hasattr(cls, name):
                setattr(cls, name, value)
                hit = True
        if not hit:
            raise SystemExit(f"no protocol class has an attribute named {name!r}")


def run_once(protocol: str, channel: ChannelConfig, workload: Workload, *,
             seed: int, trace: bool = False, settings: List[str] = None) -> Stats:
    S, R = load_protocol(protocol)
    # Fresh subclasses, so overrides from one run cannot leak into the next.
    S, R = type(S.__name__, (S,), {}), type(R.__name__, (R,), {})
    apply_settings((S, R), settings)
    return Simulator(S(), R(), channel, workload, seed=seed, trace=trace).run()


def workload_overrides(args) -> dict:
    """The explicit -n / --interval / --size / --arrival / --deadline / ...
    options, as Workload field overrides."""
    return {attr: value for attr, value in (
        ("num_messages", args.messages), ("interval", args.interval),
        ("msg_size", args.size), ("arrival", args.arrival),
        ("deadline", args.deadline), ("burst_size", args.burst_size),
        ("idle", args.idle)) if value is not None}


def build_workload(args) -> Workload:
    """Start from --workload (or the default bulk-ish workload) and apply any
    explicit overrides (see workload_overrides)."""
    if args.workload:
        if args.workload not in WORKLOADS:
            raise SystemExit(f"unknown workload {args.workload!r}; choose from {', '.join(WORKLOADS)}")
        wl = WORKLOADS[args.workload]
    else:
        wl = Workload()
    overrides = workload_overrides(args)
    if overrides and not args.workload:
        overrides.setdefault("name", "custom")
    return replace(wl, **overrides)


def add_channel_args(parser) -> None:
    g = parser.add_argument_group("channel")
    g.add_argument("--loss", type=float, default=0.0, help="packet loss probability")
    g.add_argument("--corrupt", type=float, default=0.0, help="packet corruption probability")
    g.add_argument("--delay", type=float, default=10.0, help="one-way propagation delay")
    g.add_argument("--jitter", type=float, default=0.0,
                   help="extra one-way delay, uniform in [0, jitter]; >0 allows reordering")


def add_workload_args(parser) -> None:
    g = parser.add_argument_group("workload (application scenario)")
    g.add_argument("--workload", metavar="NAME",
                   help=f"preset application scenario: {', '.join(WORKLOADS)}")
    g.add_argument("-n", "--messages", type=int, default=None, help="number of messages to send")
    g.add_argument("--interval", type=float, default=None,
                   help="(mean) time between application messages")
    g.add_argument("--size", type=int, default=None, help="message size in bytes")
    g.add_argument("--arrival", choices=("constant", "poisson", "bursty"), default=None)
    g.add_argument("--burst-size", type=float, default=None, help="bursty: mean messages per burst")
    g.add_argument("--idle", type=float, default=None, help="bursty: mean idle time between bursts")
    g.add_argument("--deadline", type=float, default=None,
                   help="latency budget; slower deliveries are counted as late")
    g.add_argument("--set", action="append", metavar="NAME=VALUE",
                   help="override a protocol class attribute, e.g. --set N=16 --set TIMEOUT=60")
