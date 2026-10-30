"""
Go-Back-N -- your implementation.

Requirements
  * Window of N packets in flight (N is a class attribute so the experiments
    can change it, e.g. with --set N=16).
  * Cumulative ACKs: the receiver always ACKs the highest in-order sequence
    number it has received.
  * One timer for the oldest unacknowledged packet; on expiry, resend the
    whole window.
  * Every message the application gives you must be delivered exactly once,
    in order, on every scenario in grade.py.

Start from example/stop_and_wait.py and the interface summary in
rdtsim/core.py.  Test with:
    python run.py student.gbn --loss 0.1 --corrupt 0.1 --trace -n 20
    python grade.py student.gbn
"""
from collections import deque

from rdtsim import Receiver as BaseReceiver, Sender as BaseSender, make_packet


class Sender(BaseSender):
    N = 8
    TIMEOUT = 40.0

    def on_init(self):
        self.base = 0
        self.next_seq = 0
        self.buffer = deque()       # application messages waiting for a window slot
        self.inflight = {}          # sequence number -> unacknowledged packet

    def on_app_message(self, data):
        self.buffer.append(data)
        self._send_available()

    def _send_available(self):
        while self.buffer and self.next_seq < self.base + self.N:
            seq = self.next_seq
            pkt = make_packet(seq=seq, data=self.buffer.popleft())
            self.inflight[seq] = pkt
            self.send(pkt)
            if self.base == seq:
                self.start_timer(self.TIMEOUT)
            self.next_seq += 1

    def on_packet(self, pkt):
        if pkt.is_corrupt() or not self.base <= pkt.ack < self.next_seq:
            return                          # corrupt, duplicate, stale or unsent ACK
        for seq in range(self.base, pkt.ack + 1):
            del self.inflight[seq]
        self.base = pkt.ack + 1
        if self.inflight:
            self.start_timer(self.TIMEOUT)   # timer now belongs to the new oldest packet
        else:
            self.stop_timer()
        self._send_available()

    def on_timer(self, tag):
        if self.inflight:
            for seq in range(self.base, self.next_seq):
                self.send(self.inflight[seq])
            self.start_timer(self.TIMEOUT)


class Receiver(BaseReceiver):
    def on_init(self):
        self.expected = 0

    def on_packet(self, pkt):
        if not pkt.is_corrupt() and pkt.seq == self.expected:
            self.deliver(pkt.data)
            self.expected += 1
        # Early, duplicate or damaged data cannot advance the cumulative ACK.
        self.send(make_packet(ack=self.expected - 1))
