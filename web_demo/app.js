"use strict";

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const escapeHTML = (value) => String(value).replace(/[&<>"']/g, (char) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"})[char]);
const sections = ["intro", "grading", "traces", "experiments"];
const sectionNames = ["Introduction", "Both protocols pass", "Follow a packet", "Experiment results"];
const commands = {
  grade_gbn: "python grade.py student.gbn",
  grade_sr: "python grade.py student.sr",
  trace_gbn: "python run.py student.gbn --loss 0.2 --corrupt 0.2 -n 4 --seed 264 --trace",
  trace_sr: "python run.py student.sr --loss 0.2 --corrupt 0.2 -n 4 --seed 251 --trace",
};
const jobs = Object.fromEntries(Object.keys(commands).map((key) => [key, {lines: [], status: "Ready to run", source: "", complete: false, success: false}]));
let sectionIndex = 0;
let traceProtocol = "gbn";
let activeCue = 0;
let experimentIndex = 0;
let data = null;
let busy = false;
let toastTimeout;

const traceStories = {
  gbn: {
    title: "Packet 3 arrives corrupted.",
    intro: "The sender still needs ACKs for 2 and 3. One timer controls recovery for both.",
    caveat: "ACK 2 was lost at t=12. Packet 2 was already delivered, but remains unacknowledged at the sender. ACK 3 later covers both packets cumulatively.",
    notes: "Run the exact command first. At t=3, packet 3 is corrupted in transit. At t=13, the receiver detects the checksum failure and does not deliver it; the damaged header even displays sequence 5. A repeated ACK 2 is also corrupted and ignored at t=23. ACK 1 arrived at t=21, so the single timer was restarted for t=61. When it fires, the sender resends both unacknowledged packets, 2 and 3. Packet 2 is lost, but it was already delivered at t=12. The valid packet 3 arrives and is delivered at t=71. ACK 3 at t=81 cumulatively clears the outstanding window. Point out result OK and 4/4 delivered.",
    cues: [
      {time: "t=3", title: "The error", text: "Data packet 3 is corrupted on its way to B.", matches: [[3, "CORRUPTED"]]},
      {time: "t=13", title: "How it noticed", text: "B rejects the damaged checksum. A also ignores the corrupt ACK at t=23.", matches: [[13, "(corrupt)"], [23, "(corrupt)"]]},
      {time: "t=61", title: "What it resent", text: "The single timer fires. Packets 2 and 3 are both resent.", matches: [[61, "timer FIRE"], [61, "A->B"]]},
      {time: "t=71", title: "How it was delivered", text: "Valid packet 3 reaches B and is delivered. ACK 3 clears the window at t=81.", matches: [[71, "B -> app"], [81, "recv"], [81, "timer stop"]]},
    ],
  },
  sr: {
    title: "ACK 1 is corrupted.",
    intro: "Message 1 reaches the application. Its damaged acknowledgement still makes the sender retry.",
    caveat: "All four messages are delivered by t=13. The trace then drains until t=113; ACK 1 recovery does not finish in that interval. Summary counters freeze at delivery, so overhead 1.00 excludes these later retries.",
    notes: "Run the exact SR command with seed 251. At t=11, receiver B sends ACK 1 and delivers message 1. The channel corrupts that ACK. At t=21, sender A rejects it because its checksum is invalid. The packet-1 timer fires at t=41 and retransmits only packet 1; that copy is corrupted, and the retry at t=81 is lost. ACK 3 is separately lost, causing its own retries at t=43 and t=83. Messages 0 through 3 were already delivered in order at t=10, 11, 12, and 13. Do not claim this trace shows final successful re-acknowledgement: it stops at the drain boundary while some ACKs are unresolved. The summary is frozen at final application delivery, which explains why it still reports A=4 and overhead 1.00. This trace demonstrates individual timers and selective retries after ACK damage.",
    cues: [
      {time: "t=11", title: "The error", text: "B sends ACK 1; the channel corrupts it.", matches: [[11, "CORRUPTED"]]},
      {time: "t=21", title: "How it noticed", text: "A rejects the corrupt ACK. Packet 1 stays unacknowledged.", matches: [[21, "(corrupt)"]]},
      {time: "t=41", title: "What it resent", text: "Timer tag=1 fires and resends only packet 1. It retries again at t=81.", matches: [[41, "timer FIRE"], [41, "A->B"], [81, "A->B"]]},
      {time: "t=11", title: "When it was delivered", text: "Message 1 was already delivered at t=11. All four arrive by t=13, before the retries.", matches: [[11, "B -> app"], [13, "B -> app"], [13, "all 4"]]},
    ],
  },
};

const experiments = [
  {
    id: "exp1_loss", title: "How expensive is an unreliable channel?", field: "loss", xLabel: "Packet loss probability",
    fixed: "Fixed: N = 8 / timeout = 40 / one-way delay = 10 / bulk workload",
    metrics: ["throughput", "overhead"],
    fact: "4.50 vs 2.06", factLabel: "GBN vs SR data packets per message at 30% loss",
    varied: "Loss probability: 0%, 5%, 10%, 20%, and 30%, in both directions.",
    observed: "Throughput falls for every protocol. At 30% loss, GBN overhead reaches 4.50; SR is 2.06. On a perfect channel, both pipelines achieve 0.3999 messages per time unit.",
    why: "GBN repeats the outstanding window after a gap. SR keeps valid packets and retries selectively. With RTT = 20, the perfect-channel estimates are 1/RTT = 0.05 for stop-and-wait and N/RTT = 0.4 for GBN and SR.",
    note: "Stop-and-wait measures 0.0501 on the perfect channel. Small differences from the theoretical rates come from the finite run and the final-delivery boundary. Overlapping points are genuine: the two pipelines match at zero loss; SR and stop-and-wait have the same rounded overhead here.",
  },
  {
    id: "exp2_window", title: "Does a larger window always help?", field: "window", xLabel: "Window size N",
    fixed: "Fixed: loss = 10% / timeout = 40 / one-way delay = 10 / bulk workload",
    metrics: ["throughput", "overhead"],
    fact: "2.63×", factLabel: "SR throughput relative to GBN at N = 32",
    varied: "Sender window N: 2, 4, 8, 16, and 32. Stop-and-wait remains a fixed N = 1 baseline.",
    observed: "SR rises to 0.4210 messages per time unit; GBN reaches 0.1600. GBN continues to improve, but its gains diminish while overhead grows to 4.34.",
    why: "A bigger pipeline fills more of each round trip. GBN also repeats more packets after an error. SR overhead stays near 1.24. At N = 2 and 4, GBN is slightly faster: cumulative ACKs can cover earlier lost ACKs.",
    note: "The dashed stop-and-wait line is the same N = 1 measurement at every plotted position, not a window sweep for that protocol. GBN shows diminishing gains in these results, not a perfectly flat plateau.",
  },
  {
    id: "exp3_workload", title: "The application changes what matters.", field: "workload", xLabel: "Application workload",
    fixed: "Fixed: loss = 10% / N = 8 / timeout = 40 / one-way delay = 10",
    metrics: ["p95_latency", "late_percent"],
    fact: "11.1% → 2.5%", factLabel: "Gaming late deliveries, from GBN to SR",
    varied: "Bulk transfer, streaming (deadline 150), gaming (60), and chat (1000). Arrival patterns and deadlines change together.",
    observed: "Gaming p95 latency is 85.7 for GBN and 50.5 for SR; late deliveries fall from 11.1% to 2.5%. Streaming p95 is 50.0 for both. Chat p95 is 50.0 for all three.",
    why: "Bulk favors throughput. Streaming and gaming favor tail latency and deadlines; buffering and selective recovery reduce delays. Chat has long idle gaps, so the application limits the rate and extra window capacity offers little benefit.",
    note: "Latency includes sender queueing; each point averages 10 per-run p95 values. The latency axis is logarithmic so all workloads remain readable. Bulk has no deadline, so late delivery is N/A. A rounded 0.0% is not a guarantee of zero late messages.",
  },
  {
    id: "exp4_timeout", title: "How should timeout relate to RTT?", field: "timeout", xLabel: "Timeout (simulated time units)",
    fixed: "Fixed: RTT = 20 / loss = 10% / N = 8 / bulk workload",
    metrics: ["throughput", "overhead"],
    fact: "25 > RTT", factLabel: "Smallest tested timeout strictly above RTT = 20",
    varied: "Timeout: 15, 20, 25, 30, 40, 60, and 80. We expected short timers to waste packets and long timers to slow recovery.",
    observed: "Timeout 15 gives the highest throughput, but overhead is 2.57 for GBN and 2.23 for SR. At 25, overhead falls to 1.94 and 1.24. Longer timeouts then slow delivery with the same rounded overhead.",
    why: "Below RTT, timers can fire while valid ACKs are still travelling. At exactly RTT, a timer can run before an ACK queued at the same time. The simulator charges no serialization or congestion penalty for extra packets, so aggressive retries can boost throughput.",
    note: "Timeout 25 is a useful lower-overhead choice among these tested values; 15 wins on measured throughput alone. This is not a universal optimum for real networks. The shipped protocol default remains TIMEOUT = 40.",
  },
];
const protocolMeta = {
  "example.stop_and_wait": {name: "Stop-and-wait", className: "baseline"},
  "student.gbn": {name: "Go-Back-N", className: "gbn"},
  "student.sr": {name: "Selective Repeat", className: "sr"},
};
const metricMeta = {
  throughput: {name: "Throughput", unit: "messages / time unit", decimals: 4},
  overhead: {name: "Retransmission overhead", unit: "data packets / message", decimals: 2},
  p95_latency: {name: "p95 latency", unit: "time units · logarithmic scale", decimals: 1},
  late_percent: {name: "Late deliveries", unit: "% of messages", decimals: 1},
};

function toast(message) {
  clearTimeout(toastTimeout);
  $("#toast").textContent = message;
  $("#toast").hidden = false;
  toastTimeout = setTimeout(() => { $("#toast").hidden = true; }, 5000);
}

function showSection(id, updateHash = true) {
  if (!sections.includes(id)) id = "intro";
  sectionIndex = sections.indexOf(id);
  $$(".scene").forEach((scene) => { scene.hidden = scene.id !== id; });
  $$("[data-section]").forEach((button) => {
    const current = button.dataset.section === id;
    button.classList.toggle("active", current);
    if (current) button.setAttribute("aria-current", "step");
    else button.removeAttribute("aria-current");
  });
  $("#previous-section").disabled = sectionIndex === 0;
  $("#section-position").innerHTML = `${sectionNames[sectionIndex]} <span>${sectionIndex + 1} / 4</span>`;
  $("#next-section").innerHTML = `${sectionNames[sectionIndex + 1] || "Back to introduction"} <span aria-hidden="true">→</span>`;
  if (updateHash && location.hash !== `#${id}`) history.pushState(null, "", `#${id}`);
  updateNotes();
  $("#main").scrollTop = 0;
  window.scrollTo({top: 0, behavior: "instant"});
}

function selectProtocol(protocol) {
  const sr = protocol === "sr";
  $$("[data-protocol]").forEach((button) => {
    button.classList.toggle("selected", button.dataset.protocol === protocol);
    button.setAttribute("aria-pressed", String(button.dataset.protocol === protocol));
  });
  $("#mechanism-label").textContent = sr ? "SELECTIVE REPEAT" : "GO-BACK-N";
  $("#mechanism-label").className = `protocol-label ${sr ? "sr" : "gbn"}-text`;
  $("#mechanism-title").innerHTML = sr ? "Individual timers.<br>Only the missing packet." : "One timer.<br>The whole outstanding window.";
  $("#mechanism-description").textContent = sr
    ? "Individual ACKs confirm each packet. The receiver buffers out-of-order data; a timeout retries only its packet."
    : "Cumulative ACKs confirm everything up to a sequence number. On timeout, resend every unacknowledged packet.";
  $("#receiver-rule").textContent = sr ? "Buffers beyond the gap" : "Accepts in order";
  $("#recovery-label").textContent = sr ? "Resend only 1" : "Resend 1, 2, 3";
  $("#protocol-memory").textContent = sr ? "Once packet 1 arrives, deliver buffered packets 1, 2, 3 in order." : "Receiver keeps only the next expected sequence.";
  const packet = (number, status, className = "") => `<div class="packet ${className}"><strong>${number}</strong><small>${status}</small></div>`;
  $("#sent-packets").innerHTML = [0,1,2,3].map((number) => packet(number, "DATA")).join("");
  $("#received-packets").innerHTML = packet(0, "DELIVERED", "received") + packet(1, "MISSING", "lost")
    + packet(2, sr ? "BUFFERED" : "DISCARDED", sr ? "received" : "discarded")
    + packet(3, sr ? "BUFFERED" : "DISCARDED", sr ? "received" : "discarded");
}

function lineMarkup(line) {
  let kind = "";
  if (/ALL SCENARIOS PASSED|^result\s+: OK/.test(line)) kind = "pass";
  else if (/LOST|CORRUPTED|\(corrupt\)|FAIL/.test(line)) kind = "fault";
  else if (/timer FIRE/.test(line)) kind = "timeout";
  const grade = line.match(/^(.*?\s+(?:PASS|FAIL)\s+)([\d.]+)(.*)$/);
  let content = escapeHTML(line);
  if (grade) content = `${escapeHTML(grade[1])}<mark class="overhead-value">${escapeHTML(grade[2])}</mark>${escapeHTML(grade[3])}`;
  else if (/^scenario\s+result/.test(line)) content = content.replace("overhead", '<mark class="overhead-value">overhead</mark>');
  return `<span class="output-line ${kind}">${content || " "}</span>`;
}

function renderJob(key, follow = false) {
  const job = jobs[key];
  if (key.startsWith("grade_")) {
    const output = $(`#output-${key}`);
    output.innerHTML = job.lines.length ? job.lines.map(lineMarkup).join("") : '<p class="empty-output">Starting Python…</p>';
    const status = $(`#status-${key}`);
    status.textContent = job.status;
    status.classList.toggle("success", job.complete && job.success);
    status.classList.toggle("failed", job.complete && !job.success);
    if (follow) output.scrollTop = output.scrollHeight;
    renderOverhead();
  } else if (key === `trace_${traceProtocol}`) {
    $("#trace-source").textContent = job.status;
    $("#trace-source").className = `run-status${job.complete ? (job.success ? " success" : " failed") : ""}`;
    $("#trace-output").innerHTML = job.lines.length ? job.lines.map(lineMarkup).join("")
      : '<p class="empty-output">Run this trace, then select a cue on the left.<br>The matching evidence will be highlighted here.</p>';
    $("#trace-line-count").textContent = job.lines.length ? `${job.lines.length} lines` : "";
    highlightCue(false);
    if (follow) $("#trace-output").scrollTop = $("#trace-output").scrollHeight;
  }
}

function parseGrade(lines) {
  return lines.map((line) => line.match(/^(.+?)\s+(PASS|FAIL)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)/))
    .filter(Boolean).map((match) => ({scenario: match[1].trim(), result: match[2], overhead: match[3]}));
}

function renderOverhead() {
  const gbn = jobs.grade_gbn;
  const sr = jobs.grade_sr;
  const a = parseGrade(gbn.lines), b = parseGrade(sr.lines);
  if (!gbn.complete || !sr.complete || !a.length || a.length !== b.length) {
    $("#overhead-comparison").innerHTML = '<p class="muted">The comparison appears after both commands finish.</p>';
    return;
  }
  const source = gbn.source === "live" && sr.source === "live" ? "Both commands ran live in this session."
    : gbn.source === "saved" && sr.source === "saved" ? "Comparison from saved rehearsals, not live output."
    : "Comparison mixes live output and a saved rehearsal; see each panel's label.";
  const stress = a.find((row) => row.scenario === "stress: loss 40%") || a[a.length - 1];
  const other = b.find((row) => row.scenario === stress.scenario);
  const scenario = stress.scenario === "stress: loss 40%" ? "Stress channel: 40% loss + 10% corruption" : stress.scenario;
  $("#overhead-comparison").innerHTML = `<p class="overhead-scenario">${escapeHTML(scenario)}</p><div class="overhead-values"><div><strong class="gbn-text">${escapeHTML(stress.overhead)}</strong><span>Go-Back-N</span></div><div><strong class="sr-text">${escapeHTML(other?.overhead ?? "N/A")}</strong><span>Selective Repeat</span></div></div><p class="comparison-source">${source}</p>`;
}

function setBusy(value) {
  busy = value;
  $$("[data-run], [data-recording], #run-both, #run-trace, #trace-recording").forEach((button) => { button.disabled = value; });
}

async function runJob(key) {
  const job = jobs[key];
  Object.assign(job, {lines: [], status: "Running live…", source: "live", complete: false, success: false});
  renderJob(key);
  const controller = new AbortController();
  const deadline = setTimeout(() => controller.abort(), 35000);
  let finished = false;
  try {
    const response = await fetch("/api/run", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({job: key}), signal: controller.signal,
    });
    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.error || "The command could not start.");
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    const receive = (line) => {
      if (!line.trim()) return;
      const event = JSON.parse(line);
      if (event.type === "line") job.lines.push(event.line);
      if (event.type === "done") {
        finished = true;
        job.complete = true;
        const marker = key.startsWith("grade") ? "ALL SCENARIOS PASSED" : "result          : OK";
        job.success = event.exit_code === 0 && !event.timed_out && job.lines.includes(marker);
        job.status = job.success ? "Passed · Live output" : event.timed_out ? "Timed out · Live output" : "Failed · Live output";
      }
    };
    while (true) {
      const {value, done} = await reader.read();
      buffer += decoder.decode(value, {stream: !done});
      const lines = buffer.split("\n");
      buffer = lines.pop();
      lines.forEach(receive);
      renderJob(key, !finished);
      if (done) break;
    }
    if (buffer.trim()) receive(buffer);
    if (!finished) throw new Error("The connection ended before the command finished.");
    renderJob(key);
    if (key === `trace_${traceProtocol}`) highlightCue(true);
    if (!job.success) toast("The command did not pass. Inspect the output or use the saved rehearsal.");
  } catch (error) {
    job.complete = true;
    job.success = false;
    job.status = "Could not finish live";
    const message = error.name === "AbortError" ? "The live command timed out. Try again or use the saved rehearsal."
      : error.message === "Failed to fetch" ? "The local server is unavailable. Start python web_demo/server.py and try again." : error.message;
    job.lines.push(`ERROR: ${message}`);
    renderJob(key);
    toast(message);
  } finally {
    clearTimeout(deadline);
  }
}

async function runJobs(keys) {
  if (busy) return;
  setBusy(true);
  try { for (const key of keys) await runJob(key); }
  finally { setBusy(false); }
}

async function loadRecording(key) {
  if (busy) return;
  setBusy(true);
  try {
    const response = await fetch(`/api/recording/${key}`);
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Saved rehearsal is unavailable.");
    const lines = result.output.trimEnd().split(/\r?\n/);
    const success = lines.includes(key.startsWith("grade") ? "ALL SCENARIOS PASSED" : "result          : OK");
    Object.assign(jobs[key], {lines, source: "saved", complete: true, success, status: "Saved rehearsal · Not live"});
    renderJob(key);
    if (key.startsWith("trace")) highlightCue(true);
    toast("Showing a saved rehearsal. This output was not run live.");
  } catch (error) { toast(error.message); }
  finally { setBusy(false); }
}

async function copyCommand(key) {
  try { await navigator.clipboard.writeText(commands[key]); toast("Command copied."); }
  catch { toast("Copy is unavailable. Select the displayed command and copy it manually."); }
}

function selectTrace(protocol) {
  traceProtocol = protocol;
  activeCue = 0;
  $$("[data-trace]").forEach((button) => {
    const selected = button.dataset.trace === protocol;
    button.classList.toggle("selected", selected);
    button.setAttribute("aria-pressed", String(selected));
  });
  const story = traceStories[protocol];
  $("#trace-story-title").textContent = story.title;
  $("#trace-story-intro").textContent = story.intro;
  $("#trace-caveat").textContent = story.caveat;
  $("#trace-command").textContent = commands[`trace_${protocol}`];
  $("#run-trace").textContent = `Run ${protocol.toUpperCase()} trace`;
  $("#trace-cues").innerHTML = story.cues.map((cue, index) => `<button class="trace-cue${index === 0 ? " selected" : ""}" data-cue="${index}" aria-pressed="${index === 0}"><span class="cue-time">${cue.time}</span><span><strong>${cue.title}</strong><small>${cue.text}</small></span></button>`).join("");
  $$("[data-cue]").forEach((button) => button.addEventListener("click", () => { activeCue = Number(button.dataset.cue); highlightCue(true); }));
  renderJob(`trace_${protocol}`);
  updateNotes();
}

function highlightCue(scroll) {
  const cue = traceStories[traceProtocol].cues[activeCue];
  $$("[data-cue]").forEach((button) => {
    const selected = Number(button.dataset.cue) === activeCue;
    button.classList.toggle("selected", selected);
    button.setAttribute("aria-pressed", String(selected));
  });
  $$("#trace-output .output-line").forEach((line) => {
    const text = line.textContent;
    const time = text.match(/^\[\s*([\d.]+)\]/);
    line.classList.toggle("highlighted", !!time && cue.matches.some(([t, phrase]) => Number(time[1]) === t && text.includes(phrase)));
  });
  const first = $("#trace-output .highlighted");
  if (scroll && first) {
    const output = $("#trace-output");
    output.scrollTo({top: first.offsetTop - output.clientHeight / 3, behavior: "instant"});
  }
}

function niceMaximum(value) {
  if (!Number.isFinite(value) || value <= 0) return 1;
  const rough = value / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const factor = [1, 2, 2.5, 5, 10].find((step) => step * power >= rough) || 10;
  return Math.ceil(value / (factor * power)) * factor * power;
}

function drawChart(experiment, rows, metric) {
  const meta = metricMeta[metric];
  const categorical = experiment.field === "workload";
  const logarithmic = metric === "p95_latency";
  const protocols = Object.keys(protocolMeta).filter((protocol) => rows.some((row) => row.protocol === protocol));
  const values = [...new Set(rows.map((row) => row[experiment.field]).filter((value) => value !== "any"))];
  if (!categorical) values.sort((a, b) => Number(a) - Number(b));
  const maxValue = Math.max(...rows.map((row) => Number(row[metric])));
  const maxY = logarithmic ? 20000 : metric === "late_percent" ? 100 : niceMaximum(maxValue);
  const left = 43, right = 389, top = 18, bottom = 185;
  const y = (value) => logarithmic
    ? bottom - (Math.log10(Math.max(value,10)) - 1) / (Math.log10(maxY) - 1) * (bottom - top)
    : bottom - value / maxY * (bottom - top);
  const x = (value) => categorical ? left + (values.indexOf(value) + .5) * (right - left) / values.length
    : left + (Number(value) - Number(values[0])) / (Number(values.at(-1)) - Number(values[0]) || 1) * (right - left);
  const ticks = logarithmic ? [10, 100, 1000, 10000] : [0, 1, 2, 3, 4].map((i) => i * maxY / 4);
  const tickFormat = (value) => value >= 1000 ? `${value / 1000}k` : Number(value.toFixed(3)).toString();
  let svg = ticks.map((value) => `<line class="grid-line" x1="${left}" x2="${right}" y1="${y(value)}" y2="${y(value)}"/><text x="${left - 12}" y="${y(value) + 4}" text-anchor="end">${tickFormat(value)}</text>`).join("");
  svg += `<line class="axis-line" x1="${left}" x2="${right}" y1="${bottom}" y2="${bottom}"/>`;
  svg += values.map((value) => `<text x="${x(value)}" y="${bottom + 21}" text-anchor="middle">${escapeHTML(experiment.field === "loss" ? `${Math.round(Number(value) * 100)}%` : value)}</text>`).join("");
  svg += `<text x="${(left + right) / 2}" y="${bottom + 44}" text-anchor="middle">${escapeHTML(experiment.xLabel)}</text>`;
  for (const [index, protocol] of protocols.entries()) {
    const info = protocolMeta[protocol];
    const series = values.map((value) => {
      const row = rows.find((candidate) => candidate.protocol === protocol && (candidate[experiment.field] === value || candidate[experiment.field] === "any"));
      return row ? {x: x(value), value: Number(row[metric]), category: value} : null;
    }).filter(Boolean);
    if (!categorical) svg += `<polyline class="series-path plot-${info.className}" points="${series.map((point) => `${point.x},${y(point.value)}`).join(" ")}"/>`;
    for (const point of series) {
      if (metric === "late_percent" && point.category === "bulk") continue;
      const displayX = protocol === "example.stop_and_wait" && experiment.field === "window" ? "fixed N=1 baseline"
        : experiment.field === "loss" ? `${Math.round(Number(point.category) * 100)}% loss` : point.category;
      const label = `${info.name}, ${displayX}: ${point.value.toFixed(meta.decimals)} ${metric === "late_percent" ? "%" : meta.unit.replace(" · logarithmic scale", "")}`;
      const props = `class="chart-point plot-${info.className}" tabindex="0" role="img" aria-label="${escapeHTML(label)}" data-value-label="${escapeHTML(label)}"`;
      if (categorical) {
        const width = Math.min(24, (right - left) / values.length / 4.6);
        const barX = point.x + (index - (protocols.length - 1) / 2) * (width + 5) - width / 2;
        const barY = y(point.value);
        svg += `<rect ${props} x="${barX}" y="${barY - (point.value === 0 ? 1 : 0)}" width="${width}" height="${Math.max(2, bottom - barY)}" rx="1"><title>${escapeHTML(label)}</title></rect>`;
      } else if (info.className === "gbn") {
        svg += `<rect ${props} x="${point.x - 3.2}" y="${y(point.value) - 3.2}" width="6.4" height="6.4"><title>${escapeHTML(label)}</title></rect>`;
      } else {
        svg += `<circle ${props} cx="${point.x}" cy="${y(point.value)}" r="${info.className === "sr" ? 3.1 : 4.6}"><title>${escapeHTML(label)}</title></circle>`;
      }
    }
  }
  if (metric === "late_percent") svg += `<text x="${x("bulk")}" y="${bottom - 10}" text-anchor="middle">N/A</text>`;
  const id = `chart-${metric}`;
  return `<figure class="chart"><figcaption id="${id}-title">${meta.name}<span>${meta.unit}</span></figcaption><svg viewBox="0 0 412 248" role="group" aria-labelledby="${id}-title" aria-describedby="${id}-description"><desc id="${id}-description">${escapeHTML(experiment.observed)} Use the data table for all exact values.</desc>${svg}</svg><output class="chart-readout" id="${id}-readout">Focus or hover a point for its exact value.</output></figure>`;
}

function selectExperiment(index) {
  experimentIndex = index;
  $$("[data-experiment]").forEach((button) => {
    const selected = Number(button.dataset.experiment) === index;
    button.classList.toggle("selected", selected);
    button.setAttribute("aria-pressed", String(selected));
  });
  updateNotes();
  if (!data) return;
  const experiment = experiments[index];
  const rows = data.experiments[experiment.id];
  $("#experiment-question").textContent = experiment.title;
  $("#experiment-fixed").textContent = experiment.fixed;
  $("#result-number").textContent = experiment.fact;
  $("#result-number-label").textContent = experiment.factLabel;
  $("#result-varied").textContent = experiment.varied;
  $("#result-observed").textContent = experiment.observed;
  $("#result-why").textContent = experiment.why;
  $("#experiment-note").textContent = experiment.note;
  $("#csv-download").href = `/assets/${experiment.id}.csv`;
  $(".chart-legend > span:first-child").hidden = index === 3;
  $("#charts").innerHTML = experiment.metrics.map((metric) => drawChart(experiment, rows, metric)).join("");
  $$(".chart-point").forEach((point) => {
    const showValue = () => { point.closest("figure").querySelector("output").textContent = point.dataset.valueLabel; };
    point.addEventListener("mouseenter", showValue);
    point.addEventListener("focus", showValue);
    point.addEventListener("click", showValue);
  });
  $("#data-table").innerHTML = `<table><caption>Experiment ${index + 1}: measured averages (10 seeds per setting)</caption><thead><tr><th scope="col">Protocol</th><th scope="col">${escapeHTML(experiment.field)}</th><th scope="col">Throughput</th><th scope="col">Overhead</th><th scope="col">p95 latency</th><th scope="col">Late %</th><th scope="col">Passed</th></tr></thead><tbody>${rows.map((row) => `<tr><td>${escapeHTML(protocolMeta[row.protocol]?.name || row.protocol)}</td><td>${escapeHTML(row[experiment.field] === "any" ? "N=1 baseline" : row[experiment.field])}</td><td>${escapeHTML(row.throughput)}</td><td>${escapeHTML(row.overhead)}</td><td>${escapeHTML(row.p95_latency)}</td><td>${row.workload && row.workload !== "bulk" ? escapeHTML(row.late_percent) : "N/A"}</td><td>${escapeHTML(row.ok)}/${escapeHTML(row.runs)}</td></tr>`).join("")}</tbody></table>`;
  $("#data-table").hidden = true;
  $("#data-toggle").setAttribute("aria-expanded", "false");
  $("#data-toggle").textContent = "View data table";
}

async function loadData() {
  $("#experiment-loading").hidden = false;
  $("#experiment-loading").textContent = "Loading experiment data…";
  try {
    const response = await fetch("/api/presentation");
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not load experiment data.");
    for (const experiment of experiments) {
      const rows = result.experiments?.[experiment.id];
      if (!Array.isArray(rows) || !rows.length || rows.some((row) => !protocolMeta[row.protocol] || experiment.metrics.some((metric) => !Number.isFinite(Number(row[metric]))))) {
        throw new Error(`The data for ${experiment.id} is missing or invalid.`);
      }
    }
    data = result;
    $("#experiment-loading").hidden = true;
    $("#experiment-content").hidden = false;
    selectExperiment(experimentIndex);
  } catch (error) {
    $("#experiment-loading").innerHTML = `<p>${escapeHTML(error.message === "Failed to fetch" ? "Start python web_demo/server.py to load the local experiment data." : error.message)}</p><button class="outline-button" id="retry-data">Retry loading data</button>`;
    $("#retry-data").addEventListener("click", loadData);
  }
}

function updateNotes() {
  const notes = {
    intro: "Introduce LIU Sin Chun, MOK Ka Kit, and YUEN Yiu Yeung. Explain that data packets and ACKs can be lost or corrupted. Checksums detect damage, sequence numbers keep order, and timers recover missing acknowledgements. Use the two protocol buttons to compare the same illustrated gap. GBN uses cumulative ACKs and one timer; it discards packets beyond the gap and repeats its outstanding window. SR acknowledges individually, buffers valid packets beyond the gap, and retries only packets whose own timers expire. Keep this section to about two minutes.",
    grading: "Run python grade.py student.gbn, then python grade.py student.sr, or click Run both protocols. Point to ALL SCENARIOS PASSED in each terminal. There are five channel types and three seeds per type, so 15 runs per protocol. The stress scenario includes 40% loss and 10% corruption. Point to the highlighted overhead column and the comparison: GBN resends more because a timeout repeats the outstanding window; SR retries individual unacknowledged packets. Overhead counts data transmissions per message. Keep this to one minute. Saved rehearsals are a fallback and must be described as recorded, not live.",
    traces: traceStories[traceProtocol].notes,
    experiments: `Allow about one minute per experiment. ${experiments[experimentIndex].varied}\n\n${experiments[experimentIndex].observed}\n\n${experiments[experimentIndex].why}\n\n${experiments[experimentIndex].note}`,
  };
  $("#notes-content").textContent = notes[sections[sectionIndex]];
}

function toggleNotes() {
  $("#speaker-notes").hidden = !$("#speaker-notes").hidden;
  $("#notes-toggle").setAttribute("aria-expanded", String(!$("#speaker-notes").hidden));
  if (!$("#speaker-notes").hidden) $("#speaker-notes").scrollIntoView({block: "nearest", behavior: "instant"});
  else $("#notes-toggle").focus();
}

let timerElapsed = 0;
let timerStarted = null;
function renderClock() {
  const seconds = Math.floor((timerElapsed + (timerStarted === null ? 0 : performance.now() - timerStarted)) / 1000);
  $("#clock").textContent = `${String(Math.floor(seconds / 60)).padStart(2,"0")}:${String(seconds % 60).padStart(2,"0")}`;
}
function toggleClock() {
  if (timerStarted === null) { timerStarted = performance.now(); $("#clock-toggle").textContent = "Pause timer"; }
  else { timerElapsed += performance.now() - timerStarted; timerStarted = null; $("#clock-toggle").textContent = "Resume timer"; }
  renderClock();
}
async function toggleFullscreen() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else { await document.documentElement.requestFullscreen(); if (timerStarted === null) toggleClock(); }
  } catch { toast("Fullscreen is unavailable in this browser. Use the browser's fullscreen shortcut."); }
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("#theme-toggle").textContent = theme === "dark" ? "Light mode" : "Dark mode";
}
let savedTheme;
try { savedTheme = localStorage.getItem("rdt-theme"); } catch { /* Storage can be disabled. */ }
setTheme(["light", "dark"].includes(savedTheme) ? savedTheme : matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
$("#theme-toggle").addEventListener("click", () => {
  const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  setTheme(theme);
  try { localStorage.setItem("rdt-theme", theme); } catch { /* Theme still works for this visit. */ }
});
$$("[data-section]").forEach((button) => button.addEventListener("click", () => showSection(button.dataset.section)));
$$("[data-go]").forEach((button) => button.addEventListener("click", () => showSection(button.dataset.go)));
$$("[data-protocol]").forEach((button) => button.addEventListener("click", () => selectProtocol(button.dataset.protocol)));
$$("[data-trace]").forEach((button) => button.addEventListener("click", () => selectTrace(button.dataset.trace)));
$$("[data-experiment]").forEach((button) => button.addEventListener("click", () => selectExperiment(Number(button.dataset.experiment))));
$$("[data-run]").forEach((button) => button.addEventListener("click", () => runJobs([button.dataset.run])));
$$("[data-recording]").forEach((button) => button.addEventListener("click", () => loadRecording(button.dataset.recording)));
$$("[data-copy]").forEach((button) => button.addEventListener("click", () => copyCommand(button.dataset.copy)));
$("#run-both").addEventListener("click", () => runJobs(["grade_gbn", "grade_sr"]));
$("#run-trace").addEventListener("click", () => runJobs([`trace_${traceProtocol}`]));
$("#trace-copy").addEventListener("click", () => copyCommand(`trace_${traceProtocol}`));
$("#trace-recording").addEventListener("click", () => loadRecording(`trace_${traceProtocol}`));
$("#previous-section").addEventListener("click", () => showSection(sections[Math.max(0,sectionIndex-1)]));
$("#next-section").addEventListener("click", () => showSection(sections[(sectionIndex+1) % sections.length]));
$("#notes-toggle").addEventListener("click", toggleNotes);
$("#close-notes").addEventListener("click", toggleNotes);
$("#clock-toggle").addEventListener("click", toggleClock);
$("#clock-reset").addEventListener("click", () => { timerElapsed = 0; timerStarted = null; $("#clock-toggle").textContent = "Start timer"; renderClock(); });
setInterval(renderClock, 500);
$("#present-button").addEventListener("click", toggleFullscreen);
document.addEventListener("fullscreenchange", () => { $("#present-button").textContent = document.fullscreenElement ? "Exit fullscreen" : "Present"; });
$("#data-toggle").addEventListener("click", () => {
  $("#data-table").hidden = !$("#data-table").hidden;
  $("#data-toggle").setAttribute("aria-expanded", String(!$("#data-table").hidden));
  $("#data-toggle").textContent = $("#data-table").hidden ? "View data table" : "Hide data table";
});
$("#original-figure").addEventListener("click", () => {
  const experiment = experiments[experimentIndex];
  $("#figure-dialog-title").textContent = `Experiment ${experimentIndex + 1}: ${experiment.title}`;
  $("#figure-image").src = `/assets/${experiment.id}.png`;
  $("#figure-image").alt = `Original plot for Experiment ${experimentIndex + 1}. ${experiment.observed}`;
  $("#figure-dialog").showModal();
});
$("#close-figure").addEventListener("click", () => $("#figure-dialog").close());
$("#figure-image").addEventListener("error", () => toast("The original figure is unavailable. The CSV charts and data table are still available."));
window.addEventListener("popstate", () => showSection(location.hash.slice(1), false));
window.addEventListener("hashchange", () => {
  const id = location.hash.slice(1);
  if (sections.includes(id)) showSection(id, false);
});
document.addEventListener("keydown", (event) => {
  if (event.ctrlKey || event.metaKey || event.altKey || event.target.closest("input, textarea, select, [contenteditable=true]") || $("#figure-dialog").open) return;
  if ((event.key === "ArrowRight" || event.key === "ArrowLeft") && !event.target.closest("svg")) {
    event.preventDefault();
    showSection(sections[Math.max(0, Math.min(sections.length-1, sectionIndex + (event.key === "ArrowRight" ? 1 : -1)))]);
  } else if (event.key.toLowerCase() === "n") toggleNotes();
  else if (event.key.toLowerCase() === "f") toggleFullscreen();
});

selectProtocol("gbn");
selectTrace("gbn");
showSection(location.hash.slice(1), false);
loadData();
