Our experiments use 500 messages per run and average the results over ten seeds. The one-way delay is ten simulated time units, so the round-trip time is twenty.

In the first experiment, we increased packet loss from zero to thirty percent while keeping the window size at eight.

On the perfect channel, both Go-Back-N and Selective Repeat reach about 0.4 messages per time unit. This is close to the theoretical estimate of eight packets per round trip: eight divided by twenty.

Stop-and-wait reaches about 0.05 because it sends only one packet per round trip.

As loss increases, throughput falls for all three protocols. Go-Back-N's overhead rises more quickly. At thirty percent loss, it sends 4.50 data packets per message, compared with 2.06 for Selective Repeat.

Go-Back-N resends outstanding packets after a timeout, while Selective Repeat keeps valid packets that arrived beyond a gap.

In the second experiment, we fixed loss at ten percent and increased the window size from two to thirty-two.

A larger window lets the sender keep more packets in flight. Selective Repeat benefits more as the window grows. With a window of thirty-two, its throughput is about 2.63 times Go-Back-N's.

Go-Back-N still improves in our measurements, but the gains become smaller as its retransmission overhead increases.

At windows of two and four, Go-Back-N is slightly faster in these runs. Its cumulative ACKs can cover earlier lost acknowledgements, which sometimes helps the sender move forward sooner.

The third experiment changes the application workload. We compared bulk transfer, streaming, gaming, and chat.

For bulk transfer, throughput matters because there is a continuous supply of data to send. Streaming and gaming also have deadlines, so we looked at p95 latency and the percentage of late messages.

For gaming at ten percent loss, Go-Back-N has 11.1 percent late deliveries, compared with 2.5 percent for Selective Repeat. Selective Repeat's buffering and selective retries reduce the time messages spend waiting behind a gap.

Chat gives a different result. There are long pauses between messages, so all three protocols have the same reported p95 latency of fifty. A larger sending window offers little benefit when the application sends so infrequently.

These are averages from this experiment. Selective Repeat still fails the five percent gaming lateness limit on the heavier grading channels.

Our final experiment changes the timeout while keeping the round-trip time at twenty.

We expected short timeouts to cause extra retransmissions and long timeouts to delay recovery.

A timeout of fifteen gives the highest measured throughput. It also leads to more transmissions because timers can expire before valid ACKs return.

Twenty-five is the smallest tested timeout above the round-trip time. It reduces overhead compared with fifteen. Increasing the timeout further slows recovery while the rounded overhead stays the same.

The simulator does not account for congestion or link-serialization delays caused by those extra transmissions, so a very short timeout can look faster here than it would on a real network.

We need to check correctness, latency, and retransmission cost separately. Both protocols deliver correctly in the tested cases, but their performance depends on the channel, workload, and settings.

Thank you. 

