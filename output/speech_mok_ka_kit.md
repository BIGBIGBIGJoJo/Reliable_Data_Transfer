In the simulation traces, A is the sender, B is the receiver, and the number in brackets is simulated time.

I'll start with packet 3 in the Go-Back-N trace.

At time 3, the channel corrupts packet 3. When it reaches B at time 13, the checksum check detects the damage, so the receiver does not deliver it.

The corrupted header shows sequence number 5, so the receiver must check the checksum before trusting the packet's contents.

The sender still has packets 2 and 3 marked as unacknowledged. Packet 2 was already delivered, but its acknowledgement was lost.

At time 61, the sender's single timer expires. Go-Back-N resends both packets because the sender has not received an acknowledgement for either one.

The retransmitted packet 3 arrives correctly at time 71 and is delivered to the application. ACK 3 reaches the sender at time 81. Because it is cumulative, it confirms receipt through packet 3 and clears the outstanding window.

The Selective Repeat trace shows what happens when an acknowledgement is corrupted.

At time 11, B receives packet 1 and delivers its message. B also sends ACK 1, but the channel corrupts that acknowledgement.

At time 21, A detects the damaged ACK and ignores it. The sender keeps waiting for a valid acknowledgement of packet 1.

At time 41, the timer for packet 1 expires, so the sender resends just that packet.

That retry is corrupted, and another retry at time 81 is lost. Packet 3 has a separate ACK problem and its own timer.

Message 1 was already delivered at time 11, and all four messages had reached the application by time 13. These retries happen after delivery.

The simulator continues for a drain period, but this trace ends before the missing acknowledgements are successfully recovered. The summary stops counting when the final message is delivered. That is why it reports an overhead of 1.00 even though the trace includes later retries.

Yiu Yeung will compare the protocols across our experiments.
