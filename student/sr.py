"""
Selective Repeat -- your implementation.

Requirements
  * Window of N packets (class attribute on both Sender and Receiver).
  * Individual ACKs: each packet is acknowledged separately.
  * One timer per in-flight packet: use the `tag` argument of start_timer /
    stop_timer / on_timer (e.g. tag=seq).  On expiry resend only that packet.
  * The receiver buffers out-of-order packets and delivers them in order as
    soon as the gap is filled.
  * Every message must be delivered exactly once, in order, on every
    scenario in grade.py.

Test with:
    python run.py student.sr --loss 0.1 --corrupt 0.1 --trace -n 20
    python grade.py student.sr
"""
from collections import deque

from rdtsim import Receiver as BaseReceiver, Sender as BaseSender, make_packet


class Sender(BaseSender):
    N = 8
    TIMEOUT = 40.0

    def on_init(self):
        self.base = 0
        self.next_seq = 0
        self.buffer = deque()
        self.inflight = {}          # only packets still awaiting their individual ACK

    def on_app_message(self, data):
        self.buffer.append(data)
        self._send_available()

    def _send_available(self):
        while self.buffer and self.next_seq < self.base + self.N:
            seq = self.next_seq
            pkt = make_packet(seq=seq, data=self.buffer.popleft())
            self.inflight[seq] = pkt
            self.send(pkt)
            self.start_timer(self.TIMEOUT, tag=seq)
            self.next_seq += 1

    def on_packet(self, pkt):
        if pkt.is_corrupt() or pkt.ack not in self.inflight:
            return                          # corrupt, duplicate, stale or unsent ACK
        self.stop_timer(tag=pkt.ack)
        del self.inflight[pkt.ack]
        # ACKs above a gap do not move the left edge of the sequence window.
        while self.base < self.next_seq and self.base not in self.inflight:
            self.base += 1
        self._send_available()

    def on_timer(self, tag):
        if tag in self.inflight:
            self.send(self.inflight[tag])
            self.start_timer(self.TIMEOUT, tag=tag)


class Receiver(BaseReceiver):
    N = 8

    def on_init(self):
        self.base = 0               # next sequence number to deliver
        self.buffer = {}            # correctly received packets within the window

    def on_packet(self, pkt):
        if pkt.is_corrupt():
            return
        if 0 <= pkt.seq < self.base:
            # A lost ACK causes retransmission even after delivery: ACK it again.
            self.send(make_packet(ack=pkt.seq))
        elif self.base <= pkt.seq < self.base + self.N:
            self.send(make_packet(ack=pkt.seq))
            self.buffer.setdefault(pkt.seq, pkt.data)
            while self.base in self.buffer:
                self.deliver(self.buffer.pop(self.base))
                self.base += 1
