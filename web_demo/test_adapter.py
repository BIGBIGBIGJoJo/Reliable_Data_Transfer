"""Check that web observation preserves the original simulation's behavior."""
from dataclasses import asdict
import unittest
from server import PROTOCOLS, settings_from, simulate
from rdtsim import ChannelConfig, Workload
from rdtsim.cli import run_once

class AdapterTests(unittest.TestCase):
    def test_observer_does_not_change_results(self):
        for seed in (1708, 251, 9):
            for key, module in PROTOCOLS.items():
                with self.subTest(seed=seed, protocol=key):
                    observed = simulate(key, settings_from({'seed': seed}))
                    baseline = run_once(module, ChannelConfig(.2, .2, 10, 0),
                                        Workload(num_messages=4, interval=1), seed=seed,
                                        settings=['TIMEOUT=40'] + (['N=8'] if key != 'sw' else []))
                    self.assertEqual(observed['stats'], asdict(baseline))
                    self.assertEqual(observed['events'][-1]['delivered'], [0, 1, 2, 3])

    def test_selective_repeat_state_at_loss_recovery(self):
        result = simulate('sr', settings_from({}))
        timeout = next(e for e in result['events'] if e['kind'] == 'timeout')
        self.assertEqual(timeout['time'], 41)
        self.assertEqual(timeout['outstanding'], [1])
        self.assertEqual(timeout['buffered'], [2, 3])
        delivery = next(e for e in result['events'] if len(e['details'].get('newDeliveries', [])) == 3)
        self.assertEqual(delivery['details']['newDeliveries'], [1, 2, 3])
        self.assertEqual(delivery['time'], 51)

    def test_invalid_settings_rejected(self):
        for raw in ({'loss': 1}, {'loss': float('nan')}, {'messages': 1.5},
                    {'seed': True}, {'timeout': ''}, {'protocol': 'os'}, []):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    settings_from(raw)

if __name__ == '__main__':
    unittest.main()
