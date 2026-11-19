# Reliable Data Transfer web presentation

From the repository root, start the local server:

```sh
python web_demo/server.py
```

Open **http://127.0.0.1:8765**. Python 3.8+ is sufficient; the demo has no extra packages, build step, or Internet dependency. Stop it with Ctrl+C. If the port is occupied, use `python web_demo/server.py --port 8766`.

## Presentation flow

1. **Introduction, about 2 minutes.** Introduce LIU Sin Chun, MOK Ka Kit, and YUEN Yiu Yeung. Switch between the two protocol explanations to compare an illustrated packet gap.
2. **Both protocols pass, about 1 minute.** Click **Run both protocols** to execute `python grade.py student.gbn`, then `python grade.py student.sr`. Both original outputs remain visible, with the overhead column highlighted and a comparison below.
3. **Follow a packet, about 3 minutes.** Run each trace, then click the four explanation cues to highlight the relevant output. The commands are exactly:

   ```sh
   python run.py student.gbn --loss 0.2 --corrupt 0.2 -n 4 --seed 264 --trace
   python run.py student.sr --loss 0.2 --corrupt 0.2 -n 4 --seed 251 --trace
   ```

4. **Experiment results, about 4 minutes.** Show loss, window, workload, and the completed timeout experiment. Each view explains what changed, the observed result, and its cause. Charts read the existing CSVs in `output/experiments`; original figures and data tables are also available. These are previously measured results, not experiments rerun during the presentation.

**Present** enters fullscreen and starts the presentation timer. Arrow keys change sections (except while inspecting chart points). **N** toggles speaker notes; **F** toggles fullscreen. Notes are displayed on the same screen, so hide them when projecting. The timer can also be started, paused, and reset in the sidebar. Theme selection is saved in this browser.

## What these exact traces show

GBN seed 264 corrupts data packet 3 at t=3. The receiver rejects it at t=13. The single timer fires at t=61 and repeats packets 2 and 3. Message 3 is delivered at t=71; cumulative ACK 3 arrives at t=81.

SR seed 251 delivers all four messages by t=13. ACK 1 is corrupted and ACK 3 is lost. Individual timers trigger retries during the simulator's drain period, but successful acknowledgement recovery is not shown before that period ends. The walkthrough explicitly explains that application delivery already happened. The summary freezes its counters at final delivery, so overhead 1.00 does **not** count the later drain-period retries. Do not describe this seed as a lost-data recovery example or claim a later successful ACK.

## Live output and rehearsal fallback

Run buttons execute the actual Python files in this repository, using the interpreter that started the server. Output streams directly to the page. The server allows only the four fixed commands, binds to loopback, limits runs to 30 seconds, and never invokes a shell.

**Use saved rehearsal** loads the checked-in transcripts in `web_demo/recordings`. The page labels those results **Saved rehearsal · Not live**. They are fallback examples, not a claim about the current code. The existing `output/demo` traces use a different seed; this web presentation does not use them.

## Verification

```sh
python -m unittest discover -s tests -v
node --check web_demo/app.js
```

The server integration tests execute all four commands through HTTP, verify their results against the rehearsal transcripts, read all four experiment datasets, and check rejection of arbitrary commands and file paths.
