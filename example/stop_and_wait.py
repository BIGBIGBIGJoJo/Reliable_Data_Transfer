"""Provided example: stop-and-wait (rdt 3.0, alternating bit).

Read this before writing your own protocols.  Run it with
    python run.py example.stop_and_wait --loss 0.2 --corrupt 0.1 -n 10 --trace
and follow one message through the trace.

One packet in flight at a time.  Sequence numbers alternate 0/1.
"""
from collections import deque

from rdtsim import Receiver as BaseReceiver, Sender as BaseSender, make_packet


class Sender(BaseSender):
    TIMEOUT = 40.0

    def on_init(self):
        self.seq = 0
        self.buffer = deque()      # messages waiting their turn
        self.inflight = None       # the packet we are waiting to have ACKed

    def on_app_message(self, data):
        self.buffer.append(data)
        self._send_next()

    def _send_next(self):
        if self.inflight is None and self.buffer:
            self.inflight = make_packet(seq=self.seq, data=self.buffer.popleft())
            self.send(self.inflight)
            self.start_timer(self.TIMEOUT)

    def on_packet(self, pkt):
        if pkt.is_corrupt() or self.inflight is None or pkt.ack != self.seq:
            return                          # garbage or a stale ACK: ignore
        self.stop_timer()
        self.inflight = None
        self.seq ^= 1
        self._send_next()

    def on_timer(self, tag):
        if self.inflight is not None:
            self.send(self.inflight)
            self.start_timer(self.TIMEOUT)


class Receiver(BaseReceiver):
    def on_init(self):
        self.expected = 0

    def on_packet(self, pkt):
        if not pkt.is_corrupt() and pkt.seq == self.expected:
            self.deliver(pkt.data)
            self.expected ^= 1
        # ACK the last correctly received sequence number (1 - expected).
        # Covers three cases: fresh packet, duplicate, and corrupt packet.
        self.send(make_packet(ack=1 - self.expected))
