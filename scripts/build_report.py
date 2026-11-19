"""Build the project report from the saved evaluator tables.

Authoring dependencies: matplotlib and reportlab. The simulation only needs
matplotlib when generating plots; this script is optional report tooling.
"""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
FIG = OUT / "report_figures"
NAMES = {"example.stop_and_wait": "Stop-and-wait", "student.gbn": "GBN", "student.sr": "SR"}
PALETTE = {"example.stop_and_wait": "#64748b", "student.gbn": "#c76a30", "student.sr": "#087f8c"}
NAVY = colors.HexColor("#163047")
TEAL = colors.HexColor("#087f8c")


def read(name):
    with (OUT / "experiments" / (name + ".csv")).open() as file:
        return list(csv.DictReader(file))


def plot_sweep(rows, axis, name):
    fig, axes = plt.subplots(1, 2, figsize=(9.2, 2.65), layout="constrained")
    for protocol, label in NAMES.items():
        selected = [r for r in rows if r["protocol"] == protocol]
        if not selected:
            continue
        for ax, metric, ylabel in zip(axes, ["throughput", "overhead"],
                                     ["Messages / time unit", "Transmissions / message"]):
            if selected[0][axis] == "any":
                ax.axhline(float(selected[0][metric]), color=PALETTE[protocol],
                           linestyle="--", label=label + " (N=1)")
            else:
                ax.plot([float(r[axis]) for r in selected], [float(r[metric]) for r in selected],
                        marker="o", markersize=4, linewidth=1.8, color=PALETTE[protocol], label=label)
            ax.set_xlabel({"loss": "Loss probability", "window": "Window size N",
                           "timeout": "Timeout (simulated time units)"}[axis])
            ax.set_ylabel(ylabel)
            ax.grid(alpha=.18)
            ax.spines[["top", "right"]].set_visible(False)
    if axis == "timeout":
        for ax in axes:
            ax.axvline(20, color="#526779", linestyle=":", linewidth=1)
        axes[0].text(21, .96, "RTT = 20", transform=axes[0].get_xaxis_transform(),
                     fontsize=8, va="top", color="#526779")
    axes[0].legend(fontsize=8, frameon=False)
    fig.savefig(FIG / (name + ".png"), dpi=220)
    plt.close(fig)


def plot_workloads(rows):
    workloads = ["bulk", "streaming", "gaming", "chat"]
    fig, axes = plt.subplots(1, 2, figsize=(9.2, 2.7), layout="constrained")
    for i, (protocol, label) in enumerate(NAMES.items()):
        selected = {r["workload"]: r for r in rows if r["protocol"] == protocol}
        axes[0].bar(np.arange(4) + (i - 1) * .23,
                    [float(selected[w]["p95_latency"]) for w in workloads],
                    width=.23, color=PALETTE[protocol], label=label)
        axes[1].bar(np.arange(3) + (i - 1) * .23,
                    [float(selected[w]["late_percent"]) for w in workloads[1:]],
                    width=.23, color=PALETTE[protocol])
    axes[0].set_xticks(range(4), workloads)
    axes[0].set_yscale("log")
    axes[0].set_ylabel("p95 latency (log scale)")
    axes[0].legend(fontsize=8, frameon=False)
    axes[1].set_xticks(range(3), workloads[1:])
    axes[1].set_ylabel("Late deliveries (%)")
    axes[1].set_ylim(0, 105)
    for ax in axes:
        ax.grid(axis="y", alpha=.18)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(FIG / "exp3_workload.png", dpi=220)
    plt.close(fig)


styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name="TitleRDT", fontName="Helvetica-Bold", fontSize=27,
                          leading=30, textColor=NAVY, spaceAfter=15))
styles.add(ParagraphStyle(name="SectionRDT", fontName="Helvetica-Bold", fontSize=18,
                          leading=22, textColor=NAVY, spaceAfter=9))
styles.add(ParagraphStyle(name="BodyRDT", fontName="Helvetica", fontSize=9.7,
                          leading=14, textColor=NAVY, spaceAfter=8))
styles.add(ParagraphStyle(name="CompactRDT", fontName="Helvetica", fontSize=9.2,
                          leading=12.5, textColor=NAVY, spaceAfter=6))
styles.add(ParagraphStyle(name="SmallRDT", fontName="Helvetica", fontSize=8,
                          leading=11, textColor=colors.HexColor("#526779"), spaceAfter=7))
styles.add(ParagraphStyle(name="CodeRDT", fontName="Courier", fontSize=8,
                          leading=11, textColor=NAVY, spaceAfter=7))
styles.add(ParagraphStyle(name="CellRDT", fontName="Helvetica", fontSize=8.5,
                          leading=12, textColor=NAVY))


def p(text, style="BodyRDT"):
    return Paragraph(text, styles[style])


def table(headers, rows, widths=None, size=8, padding=5):
    result = Table([headers] + rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
    result.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), size),
        ("LEADING", (0, 0), (-1, -1), size + 3),
        ("TOPPADDING", (0, 0), (-1, -1), padding),
        ("BOTTOMPADDING", (0, 0), (-1, -1), padding),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#f0f5f7"), colors.white]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, -1), (-1, -1), .5, colors.HexColor("#d0dde5")),
    ]))
    return result


def numeric_table(rows, axis, compact=False):
    data = []
    for r in rows:
        parameter = r[axis] if r[axis] != "any" else "fixed N=1"
        late = r["late_percent"] if axis == "workload" and r[axis] != "bulk" else "N/A"
        data.append([NAMES[r["protocol"]], parameter, r["throughput"], r["overhead"],
                     r["p50_latency"], r["p95_latency"], late, r["backlog"]])
    return table(["Protocol", axis.title(), "Rate", "Overhead", "p50", "p95", "Late %", "Backlog"],
                 data, [85, 61, 52, 54, 51, 56, 45, 47], 7.5,
                 padding=3.5 if compact else 5)


def footer(canvas, doc):
    canvas.saveState()
    width, height = A4
    canvas.setStrokeColor(TEAL)
    canvas.setLineWidth(1.3)
    canvas.line(42, height - 31, width - 42, height - 31)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#526779"))
    canvas.drawString(42, 25, "COMP4322  /  Reliable Data Transfer  /  19 November 2026")
    canvas.drawRightString(width - 42, 25, str(doc.page))
    canvas.restoreState()


def grade_rows():
    import re
    results = []
    for protocol in ("gbn", "sr"):
        text = (OUT / "validation" / ("grade_" + protocol + ".txt")).read_text(encoding="utf-8")
        if "ALL SCENARIOS PASSED" not in text:
            raise ValueError("Current grading evidence must pass before building the report")
        results.append([match.groups() for match in re.finditer(r"^(.+?)\s+(PASS|FAIL)\s+([0-9.]+)\s+[0-9.]+\s+[0-9.]+", text, re.M)])
    assert len(results[0]) == len(results[1]) == 5
    assert [r[0] for r in results[0]] == [r[0] for r in results[1]]
    return [[a[0], a[1], a[2], b[1], b[2]] for a, b in zip(*results)]


def audit_section():
    import json
    directory = OUT / "validation" / "grading_audit"
    summaries = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
    with (directory / "scenarios.csv").open(encoding="utf-8", newline="") as source:
        scenarios = list(csv.DictReader(source))
    rows = []
    for protocol in ("gbn", "sr"):
        for workload in ("custom", "bulk", "streaming", "gaming", "chat"):
            policies = {r["policy"]: str(r["passed"]) + "/5" for r in summaries if r["protocol"] == protocol and r["workload"] == workload}
            rows.append([protocol.upper(), workload, policies["correctness"], policies.get("late_5_percent", "N/A"), policies["overhead_3"]])
    gaming = []
    for name in [r["scenario"] for r in scenarios if r["protocol"] == "gbn" and r["workload"] == "gaming" and r["policy"] == "late_5_percent"]:
        pair = [next(r for r in scenarios if r["protocol"] == protocol and r["workload"] == "gaming" and r["policy"] == "late_5_percent" and r["scenario"] == name) for protocol in ("gbn", "sr")]
        gaming.append([name] + [r["late_percent"] + "% " + r["result"] for r in pair])
    return [p("Expanded grading audit: correctness vs performance", "SectionRDT"),
        p("The earlier verification covered only default correctness grading. This audit checks both protocols across all five built-in channels and all four named workloads, plus the default custom workload. It also runs the user's 5% lateness limit on every workload with a deadline and the documented overhead limit of 3 with five seeds. All 26 commands, 130 scenario-policy checks and 490 seeded runs are recorded."),
        table(["Protocol", "Workload", "Correctness", "Late <=5%", "Overhead <=3"], rows, [65, 100, 110, 110, 126]), Spacer(1, 10),
        p("Cells count passing channel scenarios out of five. Correctness and lateness checks use seeds 0-2; overhead checks use seeds 0-4. N/A means no workload deadline. Both protocols pass all delivery-correctness checks, but neither passes every optional performance constraint."),
        p("Gaming with --max-late 0.05", "SectionRDT"),
        table(["Channel scenario", "GBN late / result", "SR late / result"], gaming, [235, 138, 138]), Spacer(1, 10),
        p("The failures above are deadline misses, not missing, duplicated or out-of-order messages. Gaming has a 60-unit deadline; timeout is 40 and RTT is 20. Repeated faults and queueing can exceed the deadline. GBN's window retransmissions and discarded out-of-order packets increase delay. Passing reliability therefore does not imply passing a latency or overhead budget."),
        p("No protocol settings or grading thresholds were changed to mask failures. The thresholds are measured mean limits, not guarantees over every packet or seed. Custom deadlines, window sizes, timeouts, arrivals and arbitrary seeds form an unbounded space; this audit covers the explicitly listed built-in combinations, not every possible configuration. Reproduce with python scripts/audit_grading.py (exit 1 correctly reports policy failures). Full commands, logs and per-scenario metrics are in output/validation/grading_audit/.", "SmallRDT"), PageBreak()]


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    loss, window, workload, timeout = [read(n) for n in
                                     ["exp1_loss", "exp2_window", "exp3_workload", "exp4_timeout"]]
    plt.rcParams.update({"font.size": 10, "font.family": "DejaVu Sans"})
    plot_sweep(loss, "loss", "exp1_loss")
    plot_sweep(window, "window", "exp2_window")
    plot_workloads(workload)
    plot_sweep(timeout, "timeout", "exp4_timeout")
    story = [p("Reliable Data Transfer", "TitleRDT"),
             p("Go-Back-N and Selective Repeat<br/>Implementation and Experiments 1-4", "SectionRDT"),
             p("LIU Sin Chun / MOK Ka Kit / YUEN Yiu Yeung", "BodyRDT"),
             p("Verification updated: 19 November 2026", "SmallRDT"),
             p("Executive summary", "SectionRDT"),
             p("Both protocols deliver every message exactly once and in order across the default correctness grading scenarios. Optional latency and overhead limits are separate requirements and do not all pass. "
               "Go-Back-N uses cumulative acknowledgments and one timer. Selective Repeat stores early packets and "
               "retransmits individual unacknowledged packets. All 520 experiment runs deliver correctly. "
               "In the bulk loss sweep, Selective Repeat uses less retransmission overhead than Go-Back-N. "
               "Larger windows also favor Selective Repeat. With gaming "
               "traffic, late deliveries fall from 11.1% under Go-Back-N to 2.5% under Selective Repeat. "
               "The timeout sweep shows a tradeoff between speed and retransmission cost. "
               "These results describe this simulator and its workloads, rather than a real bandwidth-limited link."),
             p("Criteria and implementation", "SectionRDT")]
    story.append(table(["Requirement", "Completed evidence"], [
        [p("Go-Back-N", "CellRDT"), p("student/gbn.py: cumulative ACKs, one timer for the oldest outstanding packet, and retransmission of all outstanding packets on timeout.", "CellRDT")],
        [p("Selective Repeat", "CellRDT"), p("student/sr.py: individual ACKs, per-packet timers, bounded receiver buffering, and ordered delivery after a gap closes.", "CellRDT")],
        [p("Correctness", "CellRDT"), p("Default graders: 15/15 runs each. All 16 tests pass. Expanded workload audit passes delivery correctness, but some optional latency and overhead limits fail; see the audit section.", "CellRDT")],
        [p("Experiments", "CellRDT"), p("Required Experiments 1-3 and optional Experiment 4 each include plots, numeric tables and explanations. The timeout sweep adds 140 runs; all 520 experiment runs deliver correctly.", "CellRDT")],
        [p("Presentation and demos", "CellRDT"), p("Web presentation with speaker notes, live grading, GBN seed 264 and SR seed 251 trace walkthroughs, and four experiment views.", "CellRDT")],
    ], [113, 398]))
    story += [Spacer(1, 13), p("Method", "SectionRDT"),
              p("Every experiment uses 500 messages and seeds 0-9. The one-way delay is 10 time units, "
                "so RTT is 20. TIMEOUT is 40 except in Experiment 4; jitter and corruption are 0. N is 8 except in the window "
                "sweep. Loss applies to data and ACKs in both directions. Workload intervals, message sizes "
                "and deadlines retain the supplied presets. The evaluator and simulator remain unchanged."),
              p("All figures and tables come from the recorded evaluator output. Tables retain its rounding. "
                "Rate means messages per simulated time unit. Overhead counts data transmissions per message. "
                "p50 and p95 are means of the per-run percentiles, in simulated time units. Every table row is 10/10 correct. "
                "N/A means the workload has no deadline.", "SmallRDT"), PageBreak()]

    story += [p("1. Loss increases retransmission cost", "SectionRDT"),
              p("Bulk workload, N=8. Loss probability varies from 0 to 0.30. Both pipelines use the same settings.", "SmallRDT"),
              Image(str(FIG / "exp1_loss.png"), width=511, height=147),
              p("Figure 1. Throughput and data-transmission overhead across loss rates.", "SmallRDT"),
              numeric_table(loss, "loss"), Spacer(1, 10),
              p("On the perfect channel, the measured rates are 0.0501 for stop-and-wait and 0.3999 for both "
                "pipelines. They closely match 1/RTT = 0.05 and N/RTT = 0.4. Finite-run effects explain the "
                "small differences: statistics stop at the final delivery, before its ACK returns, and the final window may be partly full."),
              p("All three rates fall as loss rises. At 30% loss, SR reaches 0.0599 messages/time unit versus "
                "0.0414 for GBN, about 45% higher. GBN's overhead rises to 4.50 transmissions/message, compared "
                "with 2.06 for SR. GBN discards packets after a gap and retransmits the outstanding window. SR "
                "keeps those packets and retransmits only packets whose individual ACKs are missing."),
              p("Stop-and-wait and SR show similar per-message transmission counts, but SR overlaps multiple "
                "packets in flight. Both data loss and ACK loss can trigger retransmission. Bulk latency includes "
                "the substantial application queue that accumulates while 500 messages arrive every 0.1 time unit."), PageBreak()]

    story += [p("2. Larger windows help SR more", "SectionRDT"),
              p("Bulk workload with 10% loss. N varies over 2, 4, 8, 16 and 32. Stop-and-wait is a fixed N=1 baseline.", "SmallRDT"),
              Image(str(FIG / "exp2_window.png"), width=511, height=147),
              p("Figure 2. Throughput gains and retransmission overhead as the window grows.", "SmallRDT"),
              numeric_table(window, "window"), Spacer(1, 12),
              p("GBN throughput still increases across the measured range, but its gains diminish: it rises "
                "from 0.0645 at N=2 to 0.1600 at N=32. Meanwhile, overhead increases from 1.23 to 4.34. "
                "A larger window keeps more packets in flight, but also increases the number discarded or resent after a gap."),
              p("SR grows from 0.0574 to 0.4210 messages/time unit while overhead stays near 1.23-1.24. "
                "At N=32 it achieves about 2.63 times GBN's rate. Individual ACKs and receiver buffering "
                "allow most successfully received packets to avoid retransmission."),
              p("GBN is slightly faster at N=2 and N=4 in these runs. A later cumulative ACK can cover an "
                "earlier lost ACK. SR may have to wait for that packet's individual ACK and timeout before "
                "advancing its base. This is a useful reminder that SR does not win every configuration. "
                "The measurements show diminishing gains for GBN, rather than a completely flat plateau."), PageBreak()]

    story += [p("3. Workload changes the useful metric", "SectionRDT"),
              p("10% loss and N=8. Bulk, streaming, gaming and chat retain their original timing and deadlines.", "SmallRDT"),
              Image(str(FIG / "exp3_workload.png"), width=511, height=150),
              p("Figure 3. Latency uses a logarithmic scale. Bulk has no deadline and is excluded from the late-delivery chart.", "SmallRDT"),
              numeric_table(workload, "workload"), Spacer(1, 10),
              p("<b>Bulk:</b> throughput matters most because there is always data to send. SR reaches 0.1474, "
                "GBN 0.1216, and stop-and-wait 0.0340. Sender queuing makes the latency much greater than RTT."),
              p("<b>Streaming:</b> the interval is 33 and the deadline is 150. Both pipelines have a p95 of "
                "50 and 0.0% late deliveries after rounding. Stop-and-wait has a p95 of 243 and 14.3% late. "
                "Deadline misses and tail latency matter more than a larger nominal sending window."),
              p("<b>Gaming:</b> random arrivals average 25 and the deadline is 60. Late deliveries are 97.7% "
                "for stop-and-wait, 11.1% for GBN and 2.5% for SR. SR's p95 is 50.5 versus GBN's 85.7. "
                "Pipelining prevents a single outstanding packet from blocking all new sends, while SR limits recovery work."),
              p("<b>Chat:</b> messages are 400 apart within bursts, with mean idle gaps of 5000 and a deadline "
                "of 1000. All protocols have p95 50 and 0.0% late after rounding. Arrivals are sparse enough "
                "that the extra window rarely helps. Responsiveness and reliable delivery matter most."), PageBreak()]

    story += [p("4. Timeout trades speed for overhead", "SectionRDT"),
              p("GBN and SR only. Bulk workload, N=8, loss=0.1, RTT=20, no jitter or corruption. "
                "Seven TIMEOUT values; 500 messages and ten seeds each (140 runs).", "SmallRDT"),
              p("<b>Question:</b> How does TIMEOUT relative to RTT affect throughput, overhead and p95 latency? "
                "<b>Before running:</b> below-RTT timeouts should resend prematurely; just above RTT should "
                "balance prompt recovery and fewer wasted sends; longer timeouts should slow recovery.", "CompactRDT"),
              Image(str(FIG / "exp4_timeout.png"), width=511, height=147),
              p("Figure 4. The dotted line marks RTT=20. All rows are 10/10 correct; bulk has no deadline.", "SmallRDT"),
              numeric_table(timeout, "timeout", compact=True), Spacer(1, 8),
              p("<b>Result:</b> TIMEOUT=15 gives the highest tested rates: GBN 0.2711 and SR 0.2584, "
                "but overhead reaches 2.57 and 2.23. TIMEOUT=25 is the fastest tested value above RTT, "
                "with lower overhead of 1.94 and 1.24. Thus just above RTT offers an efficiency tradeoff, "
                "rather than the maximum measured throughput.", "CompactRDT"),
              p("At TIMEOUT=20, a timer queued at send time can fire before an ACK event queued later "
                "for that same time. At 25 and above, overhead stays stable while longer timeouts lower "
                "throughput and raise p95 latency. The lack of link serialization and congestion penalties "
                "lets aggressive retransmission improve throughput here. These tested settings do not "
                "establish a universal network optimum.", "CompactRDT"), PageBreak()]

    story += [p("Interpretation and reproducibility", "SectionRDT"),
              p("What the comparison establishes", "SectionRDT"),
              p("GBN is simpler at the receiver and can absorb some ACK losses through cumulative ACKs. "
                "SR needs receiver buffering and per-packet timer state, but avoids repeatedly sending packets "
                "the receiver already holds. With the default TIMEOUT=40, the required experiments favor SR "
                "for sustained traffic, larger windows and stricter latency targets. Sparse chat traffic "
                "shows little difference. Experiment 4 shows that aggressive timeouts trade extra "
                "transmissions for faster simulated transfer."),
              p("Limits of the model", "SectionRDT"),
              p("The channel models propagation delay, loss, corruption and optional jitter. It does not "
                "serialize packets onto a finite-rate link, model router congestion, or charge bandwidth for "
                "larger packets. Consequently, these rates are simulator results, not Mbps measurements or "
                "predictions of an Internet connection. Increasing N here has no physical-link capacity ceiling."),
              p("A shared seed reproduces the application arrivals. Different protocol behavior consumes "
                "different channel random draws, so the protocols do not receive identical packet-by-packet "
                "loss histories. These tables average ten runs and do not report confidence intervals. "
                "Small differences should therefore be interpreted cautiously."),
              p("The simulator freezes rate and overhead when the final message is delivered. It continues "
                "a drain period to catch duplicate deliveries, but later retransmissions do not increase the "
                "reported overhead. ACK transmissions are excluded from overhead. Backlog includes every "
                "generated but undelivered message, including in-flight and receiver-buffered messages."),
              p("Reproduce the results", "SectionRDT"),
              p("Follow START_HERE.txt to create a local virtual environment and install requirements.txt. From the project folder, activate it for your operating system. These commands run "
                "the checks and regenerate all four original evaluator plots, tables and CSV files."),
              p("python grade.py student.gbn<br/>python grade.py student.sr<br/>"
                "python -m unittest discover -s tests -v<br/>python scripts/run_experiments.py", "CodeRDT"),
              p("The four expanded evaluator commands are recorded in output/experiments/commands.txt. "
                "Each sweep has matching .png, .txt and .csv files. Python 3.8 or newer is required. "
                "START_HERE.txt provides macOS, Linux and Windows setup commands. Recorded run versions "
                "are retained in output/experiments/environment.txt; no environment is bundled."),
              PageBreak(),
              p("Implementation review and current verification", "SectionRDT"),
              p("Reviewed and rerun on 19 November 2026. Both implementations meet the assignment requirements; no correctness defect was found in the reviewed code or tested cases. This is evidence for the tested behavior, not an exhaustive proof for all possible channel histories."),
              p("GBN: the sender queues application messages, restricts sequence numbers to base + N, and retains unacknowledged packets. Valid cumulative ACKs advance the base and restart or stop the single timer. Timeout resends the entire outstanding window. The receiver delivers only its next expected valid packet, re-ACKing the highest contiguous sequence for duplicates, gaps and damaged data."),
              p("SR: each outstanding packet has a tagged timer and an individual ACK. The sender advances its left window edge only across contiguous acknowledged positions. The receiver buffers valid packets only within its window, delivers contiguous data exactly once, and re-ACKs previously delivered packets. Corrupt and stale ACKs cannot incorrectly advance either sender."),
              p("Default correctness grading results", "SectionRDT"),
              table(["Scenario", "GBN", "Overhead", "SR", "Overhead"], grade_rows(), [215, 55, 65, 55, 61]),
              Spacer(1, 10),
              p("Each command ends with ALL SCENARIOS PASSED: five scenarios times three seeds, 15 runs per protocol and 30 total. The stress scenario includes 40% loss and 10% corruption. GBN resends more under faults because it repeats the outstanding window; SR retries only individual unacknowledged packets."),
              p("The full unittest suite passes 16/16 tests: 10 protocol tests covering lost data/ACKs, corruption, duplicate/stale ACKs, receiver windows, reordering, empty and zero-delay workloads; plus 6 web-demo integration tests. Fresh logs are saved in output/validation/grade_gbn.txt, grade_sr.txt and unittest.txt. The 520 experiment runs are previously recorded results; they were not rerun for this verification update.", "SmallRDT"),
              PageBreak(),
              *audit_section(),
              p("Live demonstration", "SectionRDT"),
              p("Run python web_demo/server.py. The web presentation follows introduction (2 minutes), live grading (1 minute), trace walkthroughs (3 minutes), and experiment results (4 minutes)."),
              p("python run.py student.gbn --loss 0.2 --corrupt 0.2 -n 4 --seed 264 --trace", "CodeRDT"),
              p("GBN: data packet 3 is corrupted at t=3 and rejected at t=13. ACK 1 restarts the oldest-packet timer at t=21. At t=61 the sender resends packets 2 and 3, both still unacknowledged. Packet 2 was already delivered at t=12; packet 3 is finally delivered at t=71. Cumulative ACK 3 clears both at t=81."),
              p("python run.py student.sr --loss 0.2 --corrupt 0.2 -n 4 --seed 251 --trace", "CodeRDT"),
              p("SR: message 1 is delivered at t=11, but ACK 1 is corrupted. The sender ignores it at t=21. Timer 1 fires at t=41 and resends only packet 1; that retry is corrupted, and the next retry at t=81 is lost. ACK 3 is separately lost and triggers its own retries. All four application messages were already delivered by t=13. Successful final acknowledgement recovery is not shown before the drain ends at t=113. Summary overhead 1.00 excludes these later retries because counters freeze at final delivery."),
              p("The exact-command transcripts are in web_demo/recordings; integration tests verify they match fresh command output. Saved rehearsals are explicitly labeled as recorded in the web demo. Older output/demo traces use seed 1708 and are a separate illustration.", "SmallRDT"),
              p("Sources", "SectionRDT"),
              p("Project README.md, Steps 1-6, including optional Experiment 4; supplied rdtsim/core.py, rdtsim/cli.py, grade.py, evaluate.py "
                "and example/stop_and_wait.py. Course background: Week 4 Ch3-TransportLayer.pdf and Week 5 "
                "Chapter_3_v8.2.pdf, especially reliable transfer and sliding windows. Primary evidence: "
                "output/validation/, output/experiments/ and output/demo/. The timeout question and "
                "pre-run expectation are in output/experiments/exp4_plan.txt. All reported measurements come "
                "from the completed local runs.", "SmallRDT")]
    doc = SimpleDocTemplate(str(OUT / "reliable_data_transfer_report.pdf"), pagesize=A4,
                            rightMargin=42, leftMargin=42, topMargin=46, bottomMargin=44,
                            title="Reliable Data Transfer - Experiments 1-4", author="LIU Sin Chun; MOK Ka Kit; YUEN Yiu Yeung")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print(OUT / "reliable_data_transfer_report.pdf")


if __name__ == "__main__":
    main()
