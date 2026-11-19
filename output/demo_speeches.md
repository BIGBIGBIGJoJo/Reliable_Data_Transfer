# Demo speaking script

These three parts follow the 10-minute presentation flow. Bracketed lines are presentation cues.

## LIU Sin Chun: Introduction and Demo 1, about 3 minutes

[Open the introduction.]

Hi everyone. I'm LIU Sin Chun, and my group members are MOK Ka Kit and YUEN Yiu Yeung. Our project compares two reliable data transfer protocols: Go-Back-N and Selective Repeat.

The channel in our simulator can lose or corrupt packets. This can happen to both data packets and acknowledgements, or ACKs. Our job is to make sure every application message still arrives exactly once and in the correct order.

Both protocols allow several packets to travel before waiting for their acknowledgements. The main difference is how they handle a missing packet.

[Select Go-Back-N.]

Go-Back-N uses cumulative acknowledgements. For example, ACK 2 tells the sender that the receiver has received everything through packet 2 in order.

The sender uses one timer for its oldest unacknowledged packet. If that timer expires, it resends every packet that is still unacknowledged.

In this illustration, packet 1 is lost. Packets 2 and 3 reach the receiver, but it discards them because it is still waiting for packet 1. The sender eventually has to resend all three.

[Switch to Selective Repeat.]

Selective Repeat handles the same situation differently. The receiver keeps packets 2 and 3 in a buffer and acknowledges them separately.

Each packet has its own timer, so the sender can retry packet 1 without repeating the others. Once packet 1 arrives, the receiver delivers the buffered messages in order.

That saves retransmissions, although it requires more buffering and timer management.

[Open Demo 1. Run these commands using the live buttons.]

```bash
python grade.py student.gbn
python grade.py student.sr
```

Both commands end with "ALL SCENARIOS PASSED."

Each command checks five channel scenarios using three seeds, giving fifteen runs per protocol. Every run checks whether all messages arrive correctly, exactly once and in order.

[Point to the overhead column.]

Overhead means the number of data packets sent per message. A value of one means no data retransmissions were counted.

On the stress channel, Go-Back-N has an overhead of 7.11, compared with 3.38 for Selective Repeat. Go-Back-N resends more because a timeout repeats the outstanding window, while Selective Repeat retries individual unacknowledged packets.

These are the default correctness checks. The grader also supports optional limits on overhead and late deliveries, and our implementations do not pass every one of those stricter limits.

Ka Kit will now show what happens during the actual traces.

## MOK Ka Kit: Demo 2, about 3 minutes

[Open the Go-Back-N trace and run it.]

```bash
python run.py student.gbn --loss 0.2 --corrupt 0.2 -n 4 --seed 264 --trace
```

In this output, A is the sender, B is the receiver, and the number in brackets is simulated time.

I'll follow packet 3 in the Go-Back-N trace.

[Select "The error."]

At time 3, the channel corrupts packet 3. When it reaches B at time 13, the checksum check detects the damage, so the receiver does not deliver it.

The corrupted header actually shows sequence number 5. That is why the receiver must check the checksum before trusting the packet's contents.

[Select "How it noticed," then "What it resent."]

The sender still has packets 2 and 3 marked as unacknowledged. Packet 2 was already delivered, but its acknowledgement was lost.

At time 61, the sender's single timer expires. Go-Back-N resends both packets because neither has been acknowledged at the sender.

[Select "How it was delivered."]

The retransmitted packet 3 arrives correctly at time 71 and is delivered to the application. ACK 3 reaches the sender at time 81. Because it is cumulative, it confirms receipt through packet 3 and clears the outstanding window.

[Switch to Selective Repeat and run it.]

```bash
python run.py student.sr --loss 0.2 --corrupt 0.2 -n 4 --seed 251 --trace
```

This trace shows an acknowledgement problem.

[Select "The error."]

At time 11, B receives packet 1 and delivers its message. B also sends ACK 1, but the channel corrupts that acknowledgement.

[Select "How it noticed."]

At time 21, A detects the damaged ACK and ignores it. The sender therefore continues waiting for a valid acknowledgement of packet 1.

[Select "What it resent."]

At time 41, the timer tagged with sequence number 1 expires. Only packet 1 is resent by that timer.

That retry is corrupted, and another retry at time 81 is lost. Packet 3 has a separate ACK problem and its own timer.

[Select "When it was delivered."]

Notice that message 1 was already delivered at time 11. In fact, all four messages reached the application by time 13, before these retries started.

The simulator continues for a drain period, but this trace ends before the missing acknowledgements are successfully recovered. Its summary freezes the counters at final delivery, which explains why it reports overhead 1.00 even though we can see later retries.

Yiu Yeung will compare the protocols across our experiments.

## YUEN Yiu Yeung: Experiment results, about 4 minutes

[Open Experiment 1: Packet loss.]

Our experiments use 500 messages per run and average the results over ten seeds. The one-way delay is ten simulated time units, so the round-trip time is twenty.

In the first experiment, we increased packet loss from zero to thirty percent while keeping the window size at eight.

On the perfect channel, both Go-Back-N and Selective Repeat reach about 0.4 messages per time unit. This is close to the theoretical estimate of eight packets per round trip: eight divided by twenty.

Stop-and-wait reaches about 0.05 because it sends only one packet per round trip.

As loss increases, throughput falls for all three protocols. Go-Back-N's overhead rises more quickly. At thirty percent loss, it sends 4.50 data packets per message, compared with 2.06 for Selective Repeat.

This follows the behavior we explained earlier. Go-Back-N repeats outstanding packets after a timeout, while Selective Repeat keeps valid packets that arrived beyond a gap.

[Open Experiment 2: Window size.]

Here, we fixed loss at ten percent and increased the window size from two to thirty-two.

A larger window lets the sender keep more packets in flight. Selective Repeat benefits more as the window grows. At thirty-two, its throughput is about 2.63 times Go-Back-N's.

Go-Back-N still improves in our measurements, but the gains become smaller as its retransmission overhead increases.

At windows of two and four, Go-Back-N is slightly faster in these runs. Its cumulative ACKs can cover earlier lost acknowledgements, which sometimes helps the sender move forward sooner.

[Open Experiment 3: Workload.]

The third experiment changes the application workload. We compared bulk transfer, streaming, gaming, and chat.

For bulk transfer, throughput matters because there is a continuous supply of data to send. Streaming and gaming also have deadlines, so we looked at p95 latency and the percentage of late messages.

For gaming at ten percent loss, Go-Back-N has 11.1 percent late deliveries, compared with 2.5 percent for Selective Repeat. Selective Repeat's buffering and selective retries reduce the time messages spend waiting behind a gap.

Chat gives a different result. There are long pauses between messages, so all three protocols have the same reported p95 latency of fifty. A larger sending window offers little benefit when the application sends so infrequently.

These are averages from this experiment. Selective Repeat still fails the five percent gaming lateness limit on the heavier grading channels.

[Open Experiment 4: Timeout.]

Our final experiment changes the timeout while keeping the round-trip time at twenty.

We expected short timeouts to cause extra retransmissions and long timeouts to delay recovery.

Timeout fifteen gives the highest measured throughput, but it also sends more packets because timers can expire before valid ACKs return.

Twenty-five is the smallest tested timeout above the round-trip time. It reduces overhead compared with fifteen. Increasing the timeout further slows recovery while the rounded overhead stays the same.

The simulator does not charge a congestion or link-serialization penalty for those extra transmissions, so a very short timeout can look faster here than it would on a real network.

Our results show why correctness, latency, and retransmission cost need to be checked separately. Both protocols deliver correctly in the tested cases, but their performance depends on the channel, workload, and settings.

Thank you. We're ready for questions.
