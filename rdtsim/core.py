"""
rdtsim - a tiny discrete-event simulator for reliable data transfer (rdt)
protocols running over an unreliable channel.

Students implement a Sender and a Receiver (see the hooks on Entity below).
The harness supplies everything else:

  * an event queue driven by simulated time (no real sleeping),
  * a channel that randomly loses, corrupts and delays packets,
  * timers, and
  * an application layer that hands the sender messages and checks that
    the receiver delivers exactly the same messages, in order.

The interface deliberately mirrors the Kurose & Ross rdt programming
assignment, translated into Python classes.
"""
from __future__ import annotations

import copy
import heapq
import itertools
import random
import zlib
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Any, Callable, Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Packets
# ---------------------------------------------------------------------------

@dataclass
class Packet:
    """The only thing that crosses the channel.

    Protocols may use `seq` and `ack` however they like (they are plain
    ints).  `data` must be bytes.  `checksum` should be filled in with
    `compute_checksum()`; the easiest way is to build packets with
    `make_packet(...)`, which does that for you.
    """
    seq: int = 0
    ack: int = 0
    data: bytes = b""
    checksum: int = 0

    def compute_checksum(self) -> int:
        header = f"{self.seq}|{self.ack}|".encode()
        return zlib.crc32(header + bytes(self.data)) & 0xFFFFFFFF

    def is_corrupt(self) -> bool:
        """True if the packet was damaged in transit."""
        return self.checksum != self.compute_checksum()

    def __repr__(self) -> str:
        return f"Packet(seq={self.seq}, ack={self.ack}, len={len(self.data)})"


def make_packet(seq: int = 0, ack: int = 0, data: bytes = b"") -> Packet:
    """Build a packet with a valid checksum."""
    if isinstance(data, str):
        raise TypeError("Packet data must be bytes, e.g. b'hi' or text.encode()")
    pkt = Packet(seq=seq, ack=ack, data=bytes(data))
    pkt.checksum = pkt.compute_checksum()
    return pkt


# ---------------------------------------------------------------------------
# Protocol entities
# ---------------------------------------------------------------------------

class Entity:
    """Base class for both ends of the protocol.

    Methods you CALL (services from the layers below):
        send(pkt)                   hand a packet to the unreliable channel
        start_timer(delay, tag)     schedule on_timer(tag) `delay` time units
                                    from now; restarts the timer if that tag
                                    is already running
        stop_timer(tag)             cancel the timer with that tag (no-op if
                                    it is not running)
        timer_running(tag)          bool
        now()                       current simulated time
        log(msg)                    print msg in the trace (when tracing)

    Methods you IMPLEMENT (events from the layers around you):
        on_init()                   called once before the simulation starts
        on_packet(pkt)              a packet arrived from the channel
        on_timer(tag)               a timer you started expired

    `tag` defaults to None, so protocols that only need a single timer can
    ignore it entirely.
    """

    name = "?"

    def __init__(self) -> None:
        self._sim: Optional["Simulator"] = None
        self._timers: Dict[Any, int] = {}
        self._timer_gen = itertools.count()

    # -- services ----------------------------------------------------------

    def send(self, pkt: Packet) -> None:
        self._sim._channel_send(self, pkt)

    def start_timer(self, delay: float, tag: Any = None) -> None:
        if delay <= 0:
            raise ValueError(f"timer delay must be positive, got {delay}")
        gen = next(self._timer_gen)
        self._timers[tag] = gen          # replaces (restarts) any running timer
        self._sim._schedule(delay, partial(self._fire_timer, tag, gen))
        self._sim._trace(f"{self.name}  timer start  tag={tag!r} fires@{self._sim.time + delay:.2f}")

    def stop_timer(self, tag: Any = None) -> None:
        if self._timers.pop(tag, None) is not None:
            self._sim._trace(f"{self.name}  timer stop   tag={tag!r}")

    def timer_running(self, tag: Any = None) -> bool:
        return tag in self._timers

    def now(self) -> float:
        return self._sim.time

    def log(self, msg: str) -> None:
        self._sim._trace(f"{self.name}  {msg}")

    def _fire_timer(self, tag: Any, gen: int) -> None:
        # Lazy cancellation: a stopped or restarted timer leaves a stale
        # event in the queue; we recognise it by its generation number.
        if self._timers.get(tag) != gen:
            return
        del self._timers[tag]
        self._sim._trace(f"{self.name}  timer FIRE   tag={tag!r}")
        self.on_timer(tag)

    # -- hooks -------------------------------------------------------------

    def on_init(self) -> None:
        pass

    def on_packet(self, pkt: Packet) -> None:
        raise NotImplementedError

    def on_timer(self, tag: Any) -> None:
        pass


class Sender(Entity):
    """Side A.  Additionally receives messages from the application."""

    name = "A"

    def on_app_message(self, data: bytes) -> None:
        """The application wants `data` delivered reliably to the receiver.

        Messages keep coming whether or not the previous one has been
        acknowledged, so the protocol must buffer them.
        """
        raise NotImplementedError


class Receiver(Entity):
    """Side B.  Additionally delivers data up to the application."""

    name = "B"

    def deliver(self, data: bytes) -> None:
        """Hand `data` to the application.  Must be called exactly once per
        message, in the order the messages were sent."""
        self._sim._deliver(data)


# ---------------------------------------------------------------------------
# Channel model and statistics
# ---------------------------------------------------------------------------

@dataclass
class ChannelConfig:
    loss_prob: float = 0.0      # probability a packet is dropped
    corrupt_prob: float = 0.0   # probability a delivered packet is corrupted
    delay: float = 10.0         # fixed one-way propagation delay
    jitter: float = 0.0         # extra one-way delay, uniform in [0, jitter]
                                # (jitter > 0 allows packets to be reordered)

    def __post_init__(self) -> None:
        for name in ("loss_prob", "corrupt_prob"):
            p = getattr(self, name)
            if not 0.0 <= p <= 1.0:
                raise ValueError(f"{name} must be in [0, 1], got {p}")
        if self.delay < 0 or self.jitter < 0:
            raise ValueError("delay and jitter must be non-negative")


@dataclass
class Workload:
    """How the application on side A generates messages.

    arrival   "constant": one message every `interval`
              "poisson":  exponential inter-arrival times with mean `interval`
              "bursty":   bursts of ~`burst_size` messages (geometric), spaced
                          `interval` apart, separated by exponential idle
                          periods with mean `idle`
    deadline  optional latency budget; a message delivered later than this
              after it was handed to the sender counts as "late" (think
              playout buffer or game tick)

    Arrival times are drawn from their own random stream, so for a given
    seed every protocol sees exactly the same sequence of messages.
    """
    name: str = "custom"
    num_messages: int = 100
    msg_size: int = 16
    arrival: str = "constant"
    interval: float = 1.0
    burst_size: float = 1.0
    idle: float = 0.0
    deadline: Optional[float] = None

    def __post_init__(self) -> None:
        if self.arrival not in ("constant", "poisson", "bursty"):
            raise ValueError(f"unknown arrival model {self.arrival!r}")
        if self.num_messages < 0 or self.interval < 0 or self.idle < 0 or self.burst_size < 1:
            raise ValueError("workload parameters out of range")

    def arrival_times(self, rng: random.Random) -> List[float]:
        n = self.num_messages
        if self.arrival == "constant":
            return [i * self.interval for i in range(n)]
        times: List[float] = []
        t = 0.0
        if self.arrival == "poisson":
            for _ in range(n):
                times.append(t)
                t += rng.expovariate(1.0 / self.interval) if self.interval > 0 else 0.0
            return times
        # bursty
        p_stop = 1.0 / self.burst_size
        while len(times) < n:
            times.append(t)
            t += self.interval
            if rng.random() < p_stop:              # burst over; go idle
                t += rng.expovariate(1.0 / self.idle) if self.idle > 0 else 0.0
        return times


# Ready-made application scenarios.  The time unit is whatever you decide it
# is; with the default channel delay of 10 it is natural to read it as ms.
WORKLOADS: Dict[str, Workload] = {
    "bulk": Workload("bulk", num_messages=200, msg_size=1000,
                     arrival="constant", interval=0.1),
    "streaming": Workload("streaming", num_messages=300, msg_size=1400,
                          arrival="constant", interval=33, deadline=150),
    "gaming": Workload("gaming", num_messages=300, msg_size=64,
                       arrival="poisson", interval=25, deadline=60),
    "chat": Workload("chat", num_messages=90, msg_size=200,
                     arrival="bursty", interval=400, burst_size=3, idle=5000,
                     deadline=1000),
}


@dataclass
class Stats:
    workload: str
    num_messages: int
    delivered: int
    completion_time: float
    throughput: float           # messages delivered per unit of sim time
    packets_sent_A: int         # data packets the sender put on the channel
    packets_sent_B: int         # packets the receiver put on the channel
    packets_lost: int
    packets_corrupted: int
    overhead: float             # packets_sent_A / num_messages
    mean_latency: float         # app-send to app-deliver, over correct deliveries
    p50_latency: float
    p95_latency: float
    max_latency: float
    max_backlog: int            # most messages handed to the sender but not yet delivered
    deadline: Optional[float]
    late: int                   # deliveries slower than the deadline
    late_fraction: float
    events: int
    ok: bool
    errors: List[str] = field(default_factory=list)

    def summary(self) -> str:
        lines = [
            f"result          : {'OK' if self.ok else 'FAILED'}",
            f"workload        : {self.workload}, {self.delivered}/{self.num_messages} delivered",
            f"completion time : {self.completion_time:.1f}",
            f"throughput      : {self.throughput:.4f} msgs / time unit",
            f"packets sent    : A={self.packets_sent_A}  B={self.packets_sent_B}",
            f"channel         : {self.packets_lost} lost, {self.packets_corrupted} corrupted",
            f"overhead        : {self.overhead:.2f} data packets per message",
            f"latency         : mean {self.mean_latency:.1f}, p50 {self.p50_latency:.1f}, "
            f"p95 {self.p95_latency:.1f}, max {self.max_latency:.1f}",
            f"max backlog     : {self.max_backlog} messages",
        ]
        if self.deadline is not None:
            lines.append(f"deadline {self.deadline:g}    : {self.late} late "
                         f"({100 * self.late_fraction:.1f}%)")
        lines.append(f"events          : {self.events}")
        for e in self.errors:
            lines.append(f"ERROR           : {e}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Simulator
# ---------------------------------------------------------------------------

class Simulator:
    """Runs one Sender/Receiver pair over one channel with one workload.

    The application generates messages according to `workload` (default: one
    message per time unit, 100 messages).  `num_messages`, `app_interval`
    and `msg_size` are shorthands that override the workload's fields.  The
    simulation ends when the event queue empties (a stalled protocol, if
    messages are still outstanding), when `max_time` / `max_events` is
    exceeded, or `drain_time` after the receiver has delivered every
    message.  The drain period keeps the protocol running so that duplicate
    deliveries after the last message are still caught; statistics are
    taken at the moment the last message was delivered.
    """

    def __init__(
        self,
        sender: Sender,
        receiver: Receiver,
        channel: Optional[ChannelConfig] = None,
        workload: Optional[Workload] = None,
        *,
        num_messages: Optional[int] = None,
        app_interval: Optional[float] = None,
        msg_size: Optional[int] = None,
        seed: int = 0,
        max_time: float = 1e7,
        max_events: int = 2_000_000,
        drain_time: Optional[float] = None,
        trace: bool = False,
        trace_out: Callable[[str], None] = print,
    ) -> None:
        if not isinstance(sender, Sender) or not isinstance(receiver, Receiver):
            raise TypeError("sender must subclass rdtsim.Sender and receiver rdtsim.Receiver")
        self.sender = sender
        self.receiver = receiver
        self.channel = channel or ChannelConfig()
        overrides = {k: v for k, v in (("num_messages", num_messages),
                                       ("interval", app_interval),
                                       ("msg_size", msg_size)) if v is not None}
        self.workload = replace(workload or Workload(), **overrides)
        self.num_messages = self.workload.num_messages
        self.max_time = max_time
        self.max_events = max_events
        if drain_time is None:
            # Long enough for packets in flight to land and for a couple of
            # retransmission timeouts to fire.
            drain_time = max(100.0, 10 * (self.channel.delay + self.channel.jitter))
        if drain_time < 0:
            raise ValueError("drain_time must be non-negative")
        self.drain_time = drain_time
        self.trace = trace
        self.trace_out = trace_out
        self.rng = random.Random(seed)

        self.time = 0.0
        self._queue: List[Tuple[float, int, Callable[[], None]]] = []
        self._counter = itertools.count()
        self._events = 0
        self._done = False
        self._final: Optional[Dict[str, Any]] = None   # counters when the last message arrived

        n, size = self.workload.num_messages, self.workload.msg_size
        self._messages = [self._make_message(i, size) for i in range(n)]
        # Separate stream so the workload is identical across protocols.
        self._arrivals = self.workload.arrival_times(random.Random(seed * 1_000_003 + 17))
        self._sent_time: Dict[int, float] = {}
        self._delivered: List[Tuple[bytes, float]] = []
        self._errors: List[str] = []

        self._sent = {sender: 0, receiver: 0}
        self._lost = 0
        self._corrupted = 0

        for entity in (sender, receiver):
            entity._sim = self
            # Fresh timer state, even if the entity was used in an earlier run
            # or its class defines __init__ without calling super().__init__().
            entity._timers = {}
            entity._timer_gen = itertools.count()
        self._peer = {sender: receiver, receiver: sender}

    # -- public ------------------------------------------------------------

    def run(self) -> Stats:
        self.sender.on_init()
        self.receiver.on_init()
        for i, t in enumerate(self._arrivals):
            self._schedule(t, partial(self._app_message, i))

        if self.num_messages == 0:
            self._done = True
            self._finish()

        gave_up = False
        while self._queue:
            t = self._queue[0][0]
            if self._done and t > self._final["time"] + self.drain_time:
                break                                   # drain period over
            if t > self.max_time or self._events >= self.max_events:
                if not self._done:
                    limit = (f"t={self.max_time:g}" if t > self.max_time
                             else f"{self.max_events} events")
                    self._errors.append(f"gave up at {limit}: "
                                        f"{len(self._delivered)}/{self.num_messages} delivered")
                    gave_up = True
                break
            _, _, fn = heapq.heappop(self._queue)
            self.time = t
            self._events += 1
            fn()
            if self._done and self._final is None:
                self._finish()                          # after the whole event, e.g. the last ACK

        if not self._done and not gave_up:
            self._errors.append(f"protocol stalled at t={self.time:.1f}: "
                                f"{len(self._delivered)}/{self.num_messages} delivered "
                                f"and nothing left to happen (no timer running?)")
        return self._stats()

    # -- scheduling --------------------------------------------------------

    def _schedule(self, delay: float, fn: Callable[[], None]) -> None:
        heapq.heappush(self._queue, (self.time + delay, next(self._counter), fn))

    def _trace(self, msg: str) -> None:
        if self.trace:
            self.trace_out(f"[{self.time:9.2f}] {msg}")

    # -- channel -----------------------------------------------------------

    def _channel_send(self, src: Entity, pkt: Packet) -> None:
        if not isinstance(pkt, Packet):
            raise TypeError(f"send() expects a Packet, got {type(pkt).__name__}")
        if not isinstance(pkt.data, (bytes, bytearray)):
            raise TypeError("Packet.data must be bytes")
        dst = self._peer[src]
        self._sent[src] += 1
        cfg = self.channel
        label = f"{src.name}->{dst.name} {pkt!r}"

        # Copy so the sender keeping a reference (e.g. for retransmission)
        # is unaffected by corruption, and cannot "reach across" the channel.
        pkt = copy.deepcopy(pkt)

        if self.rng.random() < cfg.loss_prob:
            self._lost += 1
            self._trace(f"   chan  {label}  LOST")
            return

        note = ""
        if self.rng.random() < cfg.corrupt_prob:
            self._corrupted += 1
            self._corrupt(pkt)
            note = "  CORRUPTED"

        delay = cfg.delay + self.rng.uniform(0.0, cfg.jitter)
        self._trace(f"   chan  {label}  arrives@{self.time + delay:.2f}{note}")
        self._schedule(delay, partial(self._arrive, dst, pkt))

    def _arrive(self, dst: Entity, pkt: Packet) -> None:
        self._trace(f"{dst.name}  recv   {pkt!r}{'  (corrupt)' if pkt.is_corrupt() else ''}")
        dst.on_packet(pkt)

    def _corrupt(self, pkt: Packet) -> None:
        r = self.rng.random()
        if pkt.data and r < 0.7:
            buf = bytearray(pkt.data)
            i = self.rng.randrange(len(buf))
            buf[i] ^= self.rng.randrange(1, 256)
            pkt.data = bytes(buf)
            return
        # Shift a header field by a small amount, so a corrupted packet looks
        # plausible (ACK 2 may become ACK 4) and a protocol that forgets to
        # call is_corrupt() is caught.  Packets without data (ACKs) get seq
        # and ack corrupted equally often.
        delta = self.rng.choice((-3, -2, -1, 1, 2, 3))
        if (r < 0.85) if pkt.data else (r < 0.5):
            pkt.seq += delta
        else:
            pkt.ack += delta

    # -- application layer -------------------------------------------------

    @staticmethod
    def _make_message(i: int, size: int) -> bytes:
        label = f"MSG{i:06d}".encode()
        return label.ljust(size, b".")

    def _app_message(self, i: int) -> None:
        self._sent_time[i] = self.time
        self._trace(f"A  app -> A: message {i}")
        self.sender.on_app_message(self._messages[i])

    def _finish(self) -> None:
        """Every message has been delivered and the event that delivered the
        last one has finished: freeze the statistics and start the drain."""
        self._final = {
            "time": self.time,
            "events": self._events,
            "sent_A": self._sent[self.sender],
            "sent_B": self._sent[self.receiver],
            "lost": self._lost,
            "corrupted": self._corrupted,
        }
        self._trace(f"   sim   all {self.num_messages} messages delivered; "
                    f"draining until t={self.time + self.drain_time:.2f}")

    def _deliver(self, data: bytes) -> None:
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError(f"deliver() expects bytes, got {type(data).__name__}")
        i = len(self._delivered)
        self._delivered.append((bytes(data), self.time))
        if i >= self.num_messages:
            self._errors.append(f"t={self.time:.1f}: delivered an extra message "
                                f"after all {self.num_messages} were already delivered")
        elif data != self._messages[i]:
            try:
                j = self._messages.index(bytes(data))
                if j < i:
                    what = f"duplicate of message {j}"
                else:
                    what = f"message {j} out of order"
            except ValueError:
                what = "corrupted / unknown data"
            self._errors.append(f"t={self.time:.1f}: expected message {i} but got {what}")
        self._trace(f"B  B -> app: {data!r}")
        if len(self._delivered) >= self.num_messages:
            self._done = True

    # -- results -----------------------------------------------------------

    def _stats(self) -> Stats:
        latencies = [
            t - self._sent_time[i]
            for i, (d, t) in enumerate(self._delivered)
            if i < self.num_messages and d == self._messages[i]
        ]
        # Counters are frozen when the last message arrived, so the drain
        # period does not change throughput, overhead or event counts.
        final = self._final or {
            "time": self._delivered[-1][1] if self._delivered else self.time,
            "events": self._events,
            "sent_A": self._sent[self.sender],
            "sent_B": self._sent[self.receiver],
            "lost": self._lost,
            "corrupted": self._corrupted,
        }
        completion = final["time"]
        delivered = len(self._delivered)          # > num_messages if there were extras

        ordered = sorted(latencies)
        pct = lambda q: ordered[int(q * (len(ordered) - 1))] if ordered else 0.0
        deadline = self.workload.deadline
        late = sum(1 for l in latencies if deadline is not None and l > deadline)

        # Backlog: messages given to the sender minus messages delivered, over time.
        # At equal times count the arrival before the delivery (zero-delay
        # channels), otherwise a message would never be in the backlog.
        marks = sorted([(t, 1) for t in self._sent_time.values()] +
                       [(t, -1) for _, t in self._delivered],
                       key=lambda m: (m[0], -m[1]))
        backlog = max_backlog = 0
        for _, d in marks:
            backlog += d
            max_backlog = max(max_backlog, backlog)

        return Stats(
            workload=self.workload.name,
            num_messages=self.num_messages,
            delivered=delivered,
            completion_time=completion,
            throughput=(min(delivered, self.num_messages) / completion) if completion > 0 else 0.0,
            packets_sent_A=final["sent_A"],
            packets_sent_B=final["sent_B"],
            packets_lost=final["lost"],
            packets_corrupted=final["corrupted"],
            overhead=final["sent_A"] / self.num_messages if self.num_messages else 0.0,
            mean_latency=sum(latencies) / len(latencies) if latencies else 0.0,
            p50_latency=pct(0.50),
            p95_latency=pct(0.95),
            max_latency=max(latencies) if latencies else 0.0,
            max_backlog=max_backlog,
            deadline=deadline,
            late=late,
            late_fraction=late / len(latencies) if latencies else 0.0,
            events=final["events"],
            ok=not self._errors,
            errors=list(self._errors),
        )
