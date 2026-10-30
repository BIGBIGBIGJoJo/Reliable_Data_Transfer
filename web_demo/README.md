# Reliable Data Transfer: Interactive Lab

A local web interface for the original Go-Back-N, Selective Repeat and
stop-and-wait implementations. The protocol modules and simulator are unchanged.

## Start

Open a terminal in the project root (the folder containing `run.py`).

macOS or Linux:

```sh
python3 web_demo/server.py
```

Windows:

```powershell
py -3 web_demo/server.py
```

Open **http://127.0.0.1:8765** in a current browser. Leave the terminal open;
press Ctrl+C to stop. If the port is occupied, use `--port 8766` and open
http://127.0.0.1:8766 instead.

Python 3.8+ is sufficient for the web demo. No pip install, Node.js, internet
connection or copied virtual environment is needed to run the included build.
The server listens only on this computer. It is not an internet hosting server.

## Present

1. Start with **Lost packet** and select **Selective Repeat**.
2. Use **Next fault** to see packet 1 lost, then its timeout at t=41.
3. Observe the receiver buffer holding packets 2 and 3. Select **Next event**
   to see messages 1, 2 and 3 delivered at t=51.
4. Switch to **Go-Back-N** and repeat. It resends packets 1-3 at t=60 and
   completes delivery at t=70.
5. Use **Run both graders** to execute the supplied `grade.py` live.
6. Explore the experiment tabs and explain throughput, overhead and latency.

**Present** hides the setup and explanatory sections to focus on the live
packet diagram. **Exit focus** returns to the complete page. Playback speed
controls the presentation cadence, not the simulator's timing.

## What is live and what is recorded?

- **Simulation:** the server runs all three original Python protocols on every
  request. The browser replays that newly computed event history. The observer
  captures state after callbacks without changing their decisions.
- **Grading:** the server executes the existing graders with their default
  parameters, independently of the live simulation controls.
- **Experiments:** charts read the existing CSV files in `output/experiments/`.
  They are recorded averages, not newly computed sweeps. Regenerate them with
  the existing experiment script if desired.
- **Downloads:** the report and PowerPoint are the existing project artifacts.

The channel applies loss and corruption to both data and ACKs. The lab uses
one message per simulated time unit, zero jitter and increasing message IDs.
GBN/SR sequence numbers are increasing integers; stop-and-wait alternates bits
0 and 1. Equal seeds do not promise equal packet-by-packet loss histories.
Full-run statistics freeze at final delivery. Event playback also includes
subsequent ACK handling. Faint diagram lines preview future transmissions.

Interactive runs are bounded to 24 messages, 10,000 simulated time units and
50,000 events. A limited run is shown as incomplete rather than successful.
The original CLI remains available for larger runs and all workload options.

## Develop the UI (optional)

Node.js 20.19+ or 22.12+ and npm are needed only to change/rebuild the frontend.
From `web_demo/`:

```sh
npm ci
npm run build
```

Commit or distribute the resulting `dist/` along with the source. Do not include
`node_modules/`. For frontend development, keep the Python server running on
port 8765, then run `npm run dev` in a second terminal. Vite proxies API and file
requests to that Python server.

## Verify the adapter

From the project root:

```sh
python3 -m unittest discover -s web_demo -p 'test_*.py' -v
```

On Windows, replace `python3` with `py -3`. Tests compare observed runs against
the original simulator, verify the SR buffering example and reject bad inputs.
The preserved modules' hashes are recorded in `web_demo/module_hashes.json`.

## Design and accessibility

Geist typography, one teal accent, consistent light/dark tokens and keyboard
controls. The initial theme follows the system; the toggle saves a preference.
Channel settings collapse on phones. Tables and the sequence diagram scroll
inside their own areas when needed. Reduced-motion preferences disable the
cursor transition. Recorded charts have a numeric-table alternative.

The design-taste-frontend skill guides the presentation and explanatory
surfaces. Its marketing photography and landing-page patterns are not applied
to the working simulator; the live sequence diagram is the primary visual.
