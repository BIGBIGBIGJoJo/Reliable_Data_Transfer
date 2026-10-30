# rdtsim: Reliable Data Transfer Project

In this project you build two reliable data transfer protocols, **Go-Back-N** and **Selective Repeat**. They run on top of a simulated channel that loses, corrupts and delays packets. Then you run experiments to compare them with stop-and-wait.

The simulator runs in simulated time, so a full run takes about a second. A run is fully repeatable from its seed, and the simulator checks automatically that every message arrives exactly once and in order.

## What you get

```
rdtsim/                    the simulator (do not modify)
example/stop_and_wait.py   a complete stop-and-wait protocol: read this first
student/gbn.py             Go-Back-N: you write this
student/sr.py              Selective Repeat: you write this
run.py                     run a protocol once and print statistics
grade.py                   check that your protocol is correct
evaluate.py                run experiments and draw plots
```

## What you must hand in

1. `student/gbn.py`, which must pass `python grade.py student.gbn`
2. `student/sr.py`, which must pass `python grade.py student.sr`
3. A short report with Experiments 1–3 in Step 5: each plot, its table, and your explanation. Experiment 4 is optional.
4. A short presentation with a live demo (see Step 6)

A protocol **passes** when `grade.py` ends with `ALL SCENARIOS PASSED`. That means every message was delivered exactly once, in order, on every test channel.

---

## Step 1: Set up

You need Python 3.8 or newer, plus matplotlib for the plots:

```bash
pip install matplotlib
```

Open a terminal and change into this folder, the one that contains `run.py`. **Every command below must be run from this folder.**

```bash
cd path/to/rdtsim
```

Check that everything works:

```bash
python run.py example.stop_and_wait
```

You should see a statistics summary that starts with `result : OK`.

## Step 2: Understand the example

Read `example/stop_and_wait.py`. It is short and shows everything a protocol needs. Then watch it run on a lossy channel, event by event:

```bash
python run.py example.stop_and_wait --loss 0.2 --corrupt 0.1 -n 10 --trace
```

`--trace` prints one line per event:

```
[  0.00] A  app -> A: message 0                        the application gives message 0 to the sender
[  0.00]    chan  A->B Packet(seq=0, ...)  LOST        the channel drops the packet
[  0.00] A  timer start  tag=None fires@40.00          the sender starts its timer
[ 40.00] A  timer FIRE   tag=None                      no ACK arrived, so the timer expires
[ 40.00]    chan  A->B Packet(seq=0, ...)  arrives@50  and the sender retransmits
[ 50.00] B  recv   Packet(seq=0, ...)                  the receiver gets it
[ 50.00] B  B -> app: b'MSG000000.......'              and delivers it to the application
```

- The number in brackets is the simulated time.
- `A` is the sender and `B` is the receiver.
- `chan` lines show what the channel did to each packet.

Follow one message through the whole trace before moving on.

### The interface

A protocol is a Python file with two classes, `Sender` and `Receiver`. You write these methods:

| Method | When it is called |
|---|---|
| `on_init(self)` | once, before the simulation starts: set up your state here |
| `on_app_message(self, data)` | **sender only:** the application wants `data` delivered |
| `on_packet(self, pkt)` | a packet arrived from the channel (it may be corrupt) |
| `on_timer(self, tag)` | a timer you started has expired |

Inside those methods you can call:

| Call | What it does |
|---|---|
| `make_packet(seq=, ack=, data=)` | builds a packet with a valid checksum |
| `pkt.is_corrupt()` | `True` if the packet was damaged on the channel |
| `self.send(pkt)` | puts a packet on the unreliable channel |
| `self.start_timer(delay, tag=None)` | `on_timer(tag)` fires after `delay`; restarts the timer if it is already running |
| `self.stop_timer(tag=None)` | cancels that timer |
| `self.timer_running(tag=None)` | `True` if that timer is running |
| `self.now()` | the current simulated time |
| `self.log(msg)` | prints `msg` in the `--trace` output |
| `self.deliver(data)` | **receiver only:** passes data up to the application |

The rules:

- The application keeps sending messages whether or not earlier ones have been acknowledged, so the sender must **buffer** them.
- The receiver must call `deliver()` **exactly once per message, in order**.
- Sequence numbers can be plain integers that keep counting up (0, 1, 2, …); you don't need to wrap them around.
- Only use the calls above. Don't modify `rdtsim/` and don't access `self._sim`.

## Step 3: Implement Go-Back-N

Fill in `student/gbn.py`. The requirements are at the top of the file:

- The sender may have up to `N` unacknowledged packets in flight.
- The receiver sends **cumulative ACKs**: it always ACKs the highest in-order sequence number it has received.
- Use one timer for the oldest unacknowledged packet. When it expires, resend every unacknowledged packet.
- `N` and `TIMEOUT` must stay class attributes, because the experiments change them.

Test on a small run first, then grade:

```bash
python run.py student.gbn --loss 0.1 --corrupt 0.1 -n 20 --trace
```
```bash
python grade.py student.gbn
```

`grade.py` runs your protocol on five channels (perfect, loss, corruption, both, and heavy loss), with three seeds each.

If a scenario fails, the notes column tells you what went wrong and when. For example: `expected message 3 but got duplicate of message 1` at `t=135.8`. Rerun that case with `--trace` (using the same `--seed`) and look at what happened just before that time.

## Step 4: Implement Selective Repeat

Fill in `student/sr.py`:

- **Individual ACKs:** each packet is acknowledged separately.
- **One timer per packet:** use the packet's sequence number as the `tag`, as in `self.start_timer(self.TIMEOUT, tag=seq)`. When a timer expires, resend only that packet.
- The receiver **buffers** packets that arrive out of order, and delivers them in order as soon as the gap is filled.
- The receiver must re-ACK packets it has already delivered, because the original ACK may have been lost.

```bash
python run.py student.sr --loss 0.1 --corrupt 0.1 -n 20 --trace
```
```bash
python grade.py student.sr
```

**Do not continue until both protocols pass.**

## Step 5: Run the experiments

Each command prints a table and saves a plot. Put both in your report and explain what you see.

The default channel has a one-way delay of 10, so the round-trip time (RTT) is 20. The defaults are `N = 8` and `TIMEOUT = 40`.

### Experiment 1: Loss sweep

Vary the loss rate. Hold N = 8, delay 10 and the bulk workload fixed.

```bash
python evaluate.py example.stop_and_wait student.gbn student.sr --workload bulk --loss-sweep 0 0.05 0.1 0.2 0.3 --plot --out exp1_loss.png
```

**Explain:**
- How do throughput and overhead change with loss, for each protocol?
- On a perfect channel, compare the throughput with the theory: 1/RTT for stop-and-wait and N/RTT for the pipelined protocols.
- Why does Go-Back-N's overhead grow so much faster than Selective Repeat's?

### Experiment 2: Window sweep

Vary N. Hold the loss rate at 0.1. Stop-and-wait has no window, so it appears as a dashed N = 1 baseline.

```bash
python evaluate.py example.stop_and_wait student.gbn student.sr --workload bulk --sweep-window 2 4 8 16 32 --loss 0.1 --plot --out exp2_window.png
```

**Explain:**
- Plot throughput against N for GBN and SR.
- Why does Go-Back-N stop improving as N grows, while Selective Repeat keeps improving?

### Experiment 3: Workload sweep

Vary the application. Hold the loss rate at 0.1.

```bash
python evaluate.py example.stop_and_wait student.gbn student.sr --workload-sweep bulk streaming gaming chat --loss 0.1 --plot --out exp3_workload.png
```

| Workload | Models | Messages arrive | Deadline |
|---|---|---|---|
| `bulk` | file transfer | constantly, every 0.1 | none |
| `streaming` | 30 fps video | every 33 | 150 |
| `gaming` | game state updates | randomly, about every 25 | 60 |
| `chat` | text chat | in short bursts with long pauses | 1000 |

A message is **late** if it is delivered more than the deadline after the application sent it.

**Explain:**
- Compare p95 latency and the share of late deliveries (`late%`) for each protocol.
- For each workload, which metric matters most?
- Why does the ranking of the protocols change from one workload to another?

### Experiment 4 (optional): Your own

This experiment is not required. If you do it, include it in your report.

Ask your own question, choose what to vary, and make the plot that answers it. Two examples:

**How should TIMEOUT relate to RTT?**
```bash
python evaluate.py student.gbn student.sr --workload bulk --sweep-set TIMEOUT 15 20 25 30 40 60 80 --loss 0.1 --plot --out exp4_timeout.png
```

**Is corruption as harmful as loss?** Compare this plot with Experiment 1.
```bash
python evaluate.py student.gbn student.sr --workload bulk --corrupt-sweep 0 0.05 0.1 0.2 0.3 --plot --out exp4_corrupt.png
```

Write down your question, what you expected, the plot, and what you found.

## Step 6: Prepare your presentation

Your presentation should include two live demos, and at least one plot from Step 5.

### Demo 1: Both protocols pass

```bash
python grade.py student.gbn
```
```bash
python grade.py student.sr
```

Show that both end with `ALL SCENARIOS PASSED`. Explain what was tested: 5 channel types × 3 seeds, each checking that every message was delivered exactly once and in order. Point out the `overhead` column, and explain why Go-Back-N resends more than Selective Repeat on the same channels.

### Demo 2: A trace that shows error handling

Run a short trace on a channel with both loss and corruption:

```bash
python run.py student.sr --loss 0.2 --corrupt 0.2 -n 4 --seed 251 --trace
```
```bash
python run.py student.gbn --loss 0.2 --corrupt 0.2 -n 4 --seed 264 --trace
```

The channel's random choices depend on exactly which packets your protocol sends, so your trace may differ from your classmates'. If a trace doesn't show enough, try other seeds (`--seed 1`, `2`, `3`, …) until you find a short one that contains a lost or corrupted packet.

Walk through the trace line by line. Point out **one** lost or corrupted packet, and explain how your protocol handled it: how the problem was detected, what was resent, and how the message was finally delivered.

This table shows how each protocol should react, so you can check your explanation:

| Event | Selective Repeat | Go-Back-N |
|---|---|---|
| A data packet is **lost** | only that packet's timer fires, and only that packet is resent | the timer fires and every unacknowledged packet is resent |
| A packet arrives **out of order** | the receiver buffers it and delivers it once the gap is filled | the receiver discards it and re-sends its last ACK |
| An ACK is **lost** | the packet is resent; the receiver re-ACKs it but does not deliver it again | a later cumulative ACK covers it, often with no retransmission |
| A packet or ACK is **corrupted** | `is_corrupt()` detects it and it is ignored | same |

Prepare this before the presentation: decide which seed you will use and note the times of the interesting lines, so you can find them quickly while presenting.

---

## Reference

### Reading the results

| Column | Meaning |
|---|---|
| `throughput` | messages delivered per unit of simulated time |
| `overhead` | data packets sent per message; 1.00 means no retransmissions |
| `p50 lat` / `p95 lat` | median and 95th-percentile time from send to delivery |
| `late%` | share of messages delivered after the deadline (only for workloads with a deadline) |
| `backlog` | the most messages waiting at the sender at once |
| `ok` | how many runs delivered every message correctly |

### Useful options

| Option | Meaning |
|---|---|
| `--loss P`, `--corrupt P` | probability that a packet is lost or corrupted (in both directions) |
| `--delay D` | one-way delay (default 10) |
| `-n N` | number of messages (default 100; with `--workload`, that workload's own count) |
| `--seed S` | random seed for `run.py` |
| `--seeds K` | number of runs averaged per point in `evaluate.py` (default 5) |
| `--set NAME=VALUE` | change a protocol setting without editing code, e.g. `--set N=16 --set TIMEOUT=60` |
| `--plot --out FILE` | save a plot from `evaluate.py` |

Tips:
- Use the same `-n` and `--seeds` in every experiment, so the results can be compared. Larger values, such as `-n 500 --seeds 10`, give smoother curves.
- Don't use `--trace` with large `-n`, because it prints every event.
- Run `python run.py --help`, `python grade.py --help` or `python evaluate.py --help` for every option.

### Common problems

| Message | Fix |
|---|---|
| `can't open file '...run.py'` or `No module named 'rdtsim'` | You are in the wrong folder. `cd` into the folder that contains `run.py`. |
| `NotImplementedError` | You haven't filled in that method yet. |
| `protocol stalled ... (no timer running?)` | Nothing was left to happen, but some messages were never delivered. Usually a lost packet was never retransmitted because no timer was running. |
| `expected message i but got duplicate of message j` | The receiver delivered a message twice. Check how it handles retransmissions. |
| `matplotlib is not installed` | Run `pip install matplotlib`. |
