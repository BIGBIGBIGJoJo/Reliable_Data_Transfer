"""Local teaching UI. Runs the original protocol classes without editing them.

Start from any working directory: python web_demo/server.py
Only the Python standard library is needed to serve the prebuilt frontend.
"""
import argparse
import csv
from dataclasses import asdict
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rdtsim import ChannelConfig, Simulator, Workload
from rdtsim.cli import load_protocol

PROTOCOLS = {'gbn': 'student.gbn', 'sr': 'student.sr', 'sw': 'example.stop_and_wait'}
FILES = {'report': ('reliable_data_transfer_report.pdf', 'application/pdf'),
         'slides': ('reliable_data_transfer.pptx', 'application/vnd.openxmlformats-officedocument.presentationml.presentation')}


def settings_from(raw):
    if not isinstance(raw, dict):
        raise ValueError('Settings must be a JSON object.')
    defaults = {'loss': .2, 'corrupt': .2, 'messages': 4, 'window': 8,
                'timeout': 40, 'seed': 1708, 'delay': 10}
    limits = {'loss': (0, .5), 'corrupt': (0, .5), 'messages': (1, 24),
              'window': (1, 32), 'timeout': (5, 120), 'seed': (0, 999999), 'delay': (1, 30)}
    for key in raw:
        if key not in defaults:
            raise ValueError('Unknown setting: ' + key)
    result = {}
    for key, default in defaults.items():
        value = raw.get(key, default)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(key + ' must be a finite number.')
        low, high = limits[key]
        if not low <= value <= high:
            raise ValueError('{} must be between {} and {}.'.format(key, low, high))
        if key in ('messages', 'window', 'seed'):
            if value != int(value):
                raise ValueError(key + ' must be a whole number.')
            value = int(value)
        result[key] = value
    return result


def simulate(protocol, config):
    """Observe callback boundaries; all protocol decisions remain in original classes."""
    sender_class, receiver_class = load_protocol(PROTOCOLS[protocol])
    events, trace, deliveries = [], [], []
    sim = None

    def capture(kind, label, details=None):
        sender, receiver = sim.sender, sim.receiver
        inflight = getattr(sender, 'inflight', None)
        outstanding = sorted(inflight) if isinstance(inflight, dict) else ([] if inflight is None else [inflight.seq])
        buffered = getattr(receiver, 'buffer', {})
        events.append({'time': sim.time, 'kind': kind, 'label': label, 'details': details or {},
                       'traceEnd': len(trace), 'outstanding': outstanding,
                       'queued': len(getattr(sender, 'buffer', [])),
                       'base': getattr(sender, 'base', getattr(sender, 'seq', 0)),
                       'next': getattr(sender, 'next_seq', None),
                       'receiverBase': getattr(receiver, 'base', getattr(receiver, 'expected', 0)),
                       'buffered': sorted(buffered) if isinstance(buffered, dict) else [],
                       'delivered': list(deliveries)})

    class ObservedSender(sender_class):
        def on_app_message(self, data):
            super().on_app_message(data)
            capture('application', 'Application submits message ' + str(int(data[3:9])))

        def on_packet(self, pkt):
            bad = pkt.is_corrupt()
            super().on_packet(pkt)
            capture('corrupt' if bad else 'ack', 'Damaged ACK ignored' if bad else 'Sender receives ACK ' + str(pkt.ack), {'ack': pkt.ack, 'corrupt': bad})

        def on_timer(self, tag):
            super().on_timer(tag)
            capture('timeout', 'Timer expires' if tag is None else 'Timer expires for packet ' + str(tag), {'tag': tag})

    class ObservedReceiver(receiver_class):
        def deliver(self, data):
            super().deliver(data)
            deliveries.append(int(data[3:9]))

        def on_packet(self, pkt):
            bad = pkt.is_corrupt()
            before = len(deliveries)
            super().on_packet(pkt)
            capture('corrupt' if bad else ('delivery' if len(deliveries) > before else 'receive'),
                    'Damaged data rejected' if bad else 'Receiver gets packet ' + str(pkt.seq),
                    {'seq': pkt.seq, 'corrupt': bad, 'newDeliveries': deliveries[before:]})

    ObservedSender.TIMEOUT = config['timeout']
    if hasattr(ObservedSender, 'N'):
        ObservedSender.N = config['window']
    if hasattr(ObservedReceiver, 'N'):
        ObservedReceiver.N = config['window']
    sim = Simulator(ObservedSender(), ObservedReceiver(),
                    ChannelConfig(config['loss'], config['corrupt'], config['delay'], 0),
                    Workload(num_messages=config['messages'], interval=1), seed=config['seed'],
                    trace=True, trace_out=trace.append, max_time=10000, max_events=50000)
    stats = sim.run()
    transmissions = []
    pattern = re.compile(r'\[\s*([\d.]+)\].*chan\s+(A->B|B->A) Packet\(seq=(-?\d+), ack=(-?\d+), len=(\d+)\)\s+(.*)')
    for i, line in enumerate(trace):
        match = pattern.search(line)
        if not match:
            continue
        t, direction, seq, ack, length, tail = match.groups()
        arrival = re.search(r'arrives@([\d.]+)', tail)
        transmissions.append({'time': float(t), 'direction': direction, 'seq': int(seq),
                              'ack': int(ack), 'arrival': float(arrival.group(1)) if arrival else None,
                              'lost': 'LOST' in tail, 'corrupt': 'CORRUPTED' in tail, 'traceIndex': i})
    initial = {'time': 0, 'kind': 'start', 'label': 'Ready to send', 'details': {}, 'traceEnd': 0,
               'outstanding': [], 'queued': 0, 'base': 0, 'next': 0, 'receiverBase': 0,
               'buffered': [], 'delivered': []}
    return {'protocol': protocol, 'events': [initial] + events, 'transmissions': transmissions,
            'trace': trace, 'stats': asdict(stats)}


class Handler(SimpleHTTPRequestHandler):
    def json_response(self, body, status=200):
        payload = json.dumps(body, allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def valid_local_request(self):
        allowed = {'127.0.0.1', 'localhost', '::1'}
        host = urlparse('http://' + self.headers.get('Host', '')).hostname
        origin = self.headers.get('Origin')
        return host in allowed and (not origin or urlparse(origin).hostname in allowed)

    def do_GET(self):
        if not self.valid_local_request():
            return self.json_response({'error': 'Local access only.'}, 403)
        path = urlparse(self.path).path
        if path == '/api/experiments':
            data = {}
            for name in ('exp1_loss', 'exp2_window', 'exp3_workload', 'exp4_timeout'):
                with (ROOT / 'output/experiments' / (name + '.csv')).open() as f:
                    data[name] = list(csv.DictReader(f))
            return self.json_response(data)
        if path.startswith('/files/'):
            target = FILES.get(path.split('/')[-1])
            if not target:
                return self.json_response({'error': 'File not found.'}, 404)
            name, content_type = target
            payload = (ROOT / 'output' / name).read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Disposition', 'inline; filename="' + name + '"')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            return self.wfile.write(payload)
        if path.startswith('/api/'):
            return self.json_response({'error': 'Route not found.'}, 404)
        super().do_GET()

    def do_POST(self):
        if not self.valid_local_request():
            return self.json_response({'error': 'Local access only.'}, 403)
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 4096:
                raise ValueError('Request must contain a small JSON object.')
            raw = json.loads(self.rfile.read(size))
            path = urlparse(self.path).path
            if path == '/api/run':
                config = settings_from(raw)
                return self.json_response({'settings': config, 'runs': {key: simulate(key, config) for key in PROTOCOLS}})
            if path == '/api/grade':
                if not isinstance(raw, dict) or raw:
                    raise ValueError('Grading accepts an empty settings object.')
                results = []
                for key in ('gbn', 'sr'):
                    p = subprocess.run([sys.executable, '-B', str(ROOT / 'grade.py'), PROTOCOLS[key]],
                                       cwd=ROOT, capture_output=True, text=True, timeout=20)
                    results.append({'protocol': key, 'passed': p.returncode == 0,
                                    'output': p.stdout + p.stderr})
                return self.json_response({'results': results})
            return self.json_response({'error': 'Route not found.'}, 404)
        except (ValueError, TypeError) as exc:
            return self.json_response({'error': str(exc)}, 400)
        except subprocess.TimeoutExpired:
            return self.json_response({'error': 'Grading exceeded the time limit. Try again.'}, 504)
        except Exception as exc:
            print('Request failed:', repr(exc), file=sys.stderr)
            return self.json_response({'error': 'The run could not finish. Check the server terminal.'}, 500)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    dist = Path(__file__).resolve().parent / 'dist'
    if not (dist / 'index.html').exists():
        parser.error('Built UI missing. Run npm ci and npm run build in web_demo first.')
    server = ThreadingHTTPServer(('127.0.0.1', args.port), partial(Handler, directory=str(dist)))
    print('Reliable Data Transfer demo: http://127.0.0.1:{}'.format(args.port), flush=True)
    print('Press Ctrl+C to stop. Protocol source files are unchanged.', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
