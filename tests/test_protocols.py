"""Deterministic recovery checks beyond the supplied random-channel grades.

Run from the project root: python3 -m unittest discover -s tests -v
"""
from collections import Counter
from functools import partial
import unittest

from rdtsim import ChannelConfig, Simulator, make_packet
from student import gbn, sr


class ScriptedSimulator(Simulator):
    """Use the real simulator, dropping only a specified packet's first send."""

    def __init__(self, protocol, *, drop=None, window=4, count=8):
        sender, receiver = protocol.Sender(), protocol.Receiver()
        sender.N = window
        if hasattr(receiver, 'N'):
            receiver.N = window
        super().__init__(sender, receiver, ChannelConfig(),
                         num_messages=count, app_interval=0)
        self.drop = drop
        self.attempts = Counter()
        self.data_trace = []

    def _channel_send(self, source, packet):
        number = packet.seq if source is self.sender else packet.ack
        key = (source.name, number)
        self.attempts[key] += 1
        if source is self.sender:
            self.data_trace.append((self.time, number))
        if key == self.drop and self.attempts[key] == 1:
            self.channel.loss_prob = 1.0
            try:
                super()._channel_send(source, packet)
            finally:
                self.channel.loss_prob = 0.0
        else:
            super()._channel_send(source, packet)


class RecoveryTests(unittest.TestCase):
    def test_gbn_lost_data_retransmits_whole_outstanding_window(self):
        sim = ScriptedSimulator(gbn, drop=('A', 1), count=4)
        result = sim.run()
        self.assertTrue(result.ok, result.errors)
        self.assertEqual([sim.attempts[('A', seq)] for seq in range(4)],
                         [1, 2, 2, 2])

    def test_sr_lost_data_retransmits_only_missing_packet(self):
        sim = ScriptedSimulator(sr, drop=('A', 1), count=4)
        result = sim.run()
        self.assertTrue(result.ok, result.errors)
        self.assertEqual([sim.attempts[('A', seq)] for seq in range(4)],
                         [1, 2, 1, 1])

    def test_gbn_later_cumulative_ack_covers_a_lost_ack(self):
        sim = ScriptedSimulator(gbn, drop=('B', 0))
        result = sim.run()
        self.assertTrue(result.ok, result.errors)
        self.assertTrue(all(sim.attempts[('A', seq)] == 1 for seq in range(8)))
        self.assertEqual(next(t for t, seq in sim.data_trace if seq == 4), 20)

    def test_sr_lost_ack_retransmits_without_redelivery_and_holds_window(self):
        sim = ScriptedSimulator(sr, drop=('B', 0))
        result = sim.run()
        self.assertTrue(result.ok, result.errors)
        self.assertEqual(result.delivered, 8)
        self.assertEqual(sim.attempts[('A', 0)], 2)
        self.assertEqual(sim.attempts[('B', 0)], 2)
        self.assertTrue(all(sim.attempts[('A', seq)] == 1 for seq in range(1, 8)))
        # ACKs for 1, 2, 3 arrive at t=20 but cannot move past missing ACK 0.
        self.assertEqual(next(t for t, seq in sim.data_trace if seq == 4), 60)

    def test_corrupt_unsent_repeated_and_stale_acks_do_not_change_sends(self):
        for protocol in (gbn, sr):
            with self.subTest(protocol=protocol.__name__):
                baseline = ScriptedSimulator(protocol, count=20)
                self.assertTrue(baseline.run().ok)
                sim = ScriptedSimulator(protocol, count=20)
                damaged = make_packet(ack=0)
                damaged.ack = 3                 # plausible, but checksum is now invalid
                arrivals = [(1, damaged), (2, make_packet(ack=100)),
                            (3, make_packet(ack=-1)), (21, make_packet(ack=0)),
                            (22, make_packet(ack=0)), (70, make_packet(ack=1))]
                for when, packet in arrivals:
                    sim._schedule(when, partial(sim.sender.on_packet, packet))
                result = sim.run()
                self.assertTrue(result.ok, result.errors)
                self.assertEqual(sim.data_trace, baseline.data_trace)

    def test_empty_workload_sends_nothing(self):
        for protocol in (gbn, sr):
            with self.subTest(protocol=protocol.__name__):
                sim = ScriptedSimulator(protocol, count=0)
                result = sim.run()
                self.assertTrue(result.ok, result.errors)
                self.assertEqual(result.delivered, 0)
                self.assertEqual(sim.attempts, {})

    def test_single_message_recovers_lost_ack_without_duplicate_delivery(self):
        for protocol in (gbn, sr):
            with self.subTest(protocol=protocol.__name__):
                sim = ScriptedSimulator(protocol, drop=('B', 0), count=1)
                result = sim.run()
                self.assertTrue(result.ok, result.errors)
                self.assertEqual(result.delivered, 1)
                self.assertEqual(sim.attempts[('A', 0)], 2)

    def test_small_and_large_windows_survive_reordering_and_short_timeout(self):
        for protocol in (gbn, sr):
            for window in (1, 2, 32):
                with self.subTest(protocol=protocol.__name__, window=window):
                    sender, receiver = protocol.Sender(), protocol.Receiver()
                    sender.N, sender.TIMEOUT = window, 15
                    if hasattr(receiver, 'N'):
                        receiver.N = window
                    result = Simulator(sender, receiver,
                                       ChannelConfig(0.1, 0.1, 10, 25),
                                       num_messages=80, app_interval=0, seed=7).run()
                    self.assertTrue(result.ok, result.errors)
                    self.assertEqual(result.delivered, 80)

    def test_zero_delay_burst_delivers_every_message(self):
        for protocol in (gbn, sr):
            with self.subTest(protocol=protocol.__name__):
                result = Simulator(protocol.Sender(), protocol.Receiver(),
                                   ChannelConfig(delay=0), num_messages=100,
                                   app_interval=0).run()
                self.assertTrue(result.ok, result.errors)
                self.assertEqual(result.delivered, 100)


class ReceiverWindowTests(unittest.TestCase):
    def test_sr_buffers_only_its_window_and_delivers_each_message_once(self):
        receiver = sr.Receiver()
        receiver.N = 4
        acknowledgements, delivered = [], []
        receiver.send = lambda packet: acknowledgements.append(packet.ack)
        receiver.deliver = delivered.append
        receiver.on_init()

        receiver.on_packet(make_packet(seq=2, data=b'C'))
        receiver.on_packet(make_packet(seq=2, data=b'C'))  # duplicate buffered packet
        receiver.on_packet(make_packet(seq=4, data=b'E'))  # beyond receive window
        damaged = make_packet(seq=0, data=b'A')
        damaged.data = b'bad'
        receiver.on_packet(damaged)
        self.assertEqual(delivered, [])
        self.assertEqual(acknowledgements, [2, 2])

        receiver.on_packet(make_packet(seq=0, data=b'A'))
        self.assertEqual(delivered, [b'A'])
        receiver.on_packet(make_packet(seq=1, data=b'B'))
        self.assertEqual(delivered, [b'A', b'B', b'C'])
        receiver.on_packet(make_packet(seq=0, data=b'A'))  # old data gets another ACK
        receiver.on_packet(make_packet(seq=3, data=b'D'))
        self.assertEqual(delivered, [b'A', b'B', b'C', b'D'])
        receiver.on_packet(make_packet(seq=4, data=b'E'))
        self.assertEqual(delivered, [b'A', b'B', b'C', b'D', b'E'])
        self.assertEqual(acknowledgements, [2, 2, 0, 1, 0, 3, 4])


if __name__ == '__main__':
    unittest.main()
