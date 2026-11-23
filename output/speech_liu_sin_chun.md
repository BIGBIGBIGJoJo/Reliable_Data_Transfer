Hi everyone. I'm LIU Sin Chun, and my group members are MOK Ka Kit and YUEN Yiu Yeung. Our project compares two reliable data transfer protocols: Go-Back-N and Selective Repeat.

Our simulator can lose or corrupt both data packets and acknowledgements, which we call ACKs. Our job is to make sure every application message still arrives exactly once and in the correct order.

Both protocols let the sender send several packets before waiting for acknowledgements. The main difference is how they handle a missing packet.

Go-Back-N uses cumulative acknowledgements. For example, ACK 2 tells the sender that the receiver has received everything through packet 2 in order.

The sender uses one timer for its oldest unacknowledged packet. If that timer expires, it resends every packet that is still unacknowledged.

For example, suppose packet 1 is lost. Packets 2 and 3 reach the receiver, but it discards them because it is still waiting for packet 1. The sender eventually has to resend all three.

Selective Repeat handles the same situation differently. The receiver keeps packets 2 and 3 in a buffer and acknowledges them separately.

Each packet has its own timer, so the sender can resend packet 1 without resending the others. Once packet 1 arrives, the receiver delivers the buffered messages in order.

That saves retransmissions, although it requires more buffering and timer management.

Both protocols pass all the default grading scenarios.

The grader checks five channel scenarios with three seeds each. That gives us fifteen runs per protocol. Every run checks whether all messages arrive correctly, exactly once and in order.

Overhead means the number of data packets sent per message. A value of one means no data retransmissions were counted.

On the stress channel, Go-Back-N has an overhead of 7.11, compared with 3.38 for Selective Repeat. Go-Back-N resends more because a timeout repeats the outstanding window, while Selective Repeat retries individual unacknowledged packets.

These are the default correctness checks. The grader also supports optional limits on overhead and late deliveries, and our implementations do not pass every one of those stricter limits.

Ka Kit will explain what happens in the simulation traces.
