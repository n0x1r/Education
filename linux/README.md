# Rooted · Linux, from the roots up

A local Linux learning application covering the eight requested subjects. Course logic, grading, terminal simulation, downloadable exercises, HTTP serving and SQLite persistence are written in **Python using only the standard library**. The browser interface uses HTML, CSS and a small vanilla JavaScript client. There is no Node build, external font, CDN, account or runtime internet dependency.

## Android edition

A standalone Android edition is available in [`../android`](../android/README.md). It bundles this Python package and course assets, so core learning works without Termux, a cloud connection or a separate Python installation. Android-native adapters provide document-picker downloads, clipboard copying and printing. The app still uses simulated Linux practice; it does not grant a device-root shell.

## Start on Linux

Requires Python **3.10 or newer** and a modern browser.

```bash
cd linux
python3 -m rooted.app --open
```

Open **http://127.0.0.1:8765** if your browser does not launch automatically. `./run.sh` is an alternative launcher. Stop the server with Ctrl-C. Run as an ordinary user; sudo is unnecessary.

Optional installation into a virtual environment:

```bash
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install .
rooted --open
```

The direct source command requires no installation or downloaded packages. Virtual environments and installation can require distribution-specific Python packages. The application also runs on macOS or Windows with a suitable Python version, but real practice worksheets target Linux.

## The learning lab in 1.2

The new workspace uses **Terminal charcoal** (a dark slate/mint palette) by default, with **Daylight slate** and 16/18/20px reading sizes available in the header. Preferences are saved in the same local learner database. A compact sidebar, contextual assistant button, and Ctrl/Command-K command menu make navigation and command lookup easier.

**Rooted assistant** is a local course companion. Its default **Offline course coach** is deterministic, not a generative model: it retrieves authored material, explains distinctions, breaks down supported commands, suggests a study plan from saved work, and gives progressive nudges based on the selected lesson or Lab Studio mission. Replies link back to their sources. It does not execute suggested commands, inspect a real host, award proficiency, or claim institutional affiliation. It admits when the course does not support an answer.

The conversation is saved locally, bounded to the most recent 24 messages. Clearing it removes only that conversation, including pending replies; notes, progress and lab data stay intact. Use **Ask about this lesson**, **Ask for coaching**, or the floating **Ask Rooted** button to provide context.

**Interactive studios** provide formative experiments beyond reference tables:

- **Permission workbench:** toggle the nine basic mode bits, predict the octal mode and compare file versus directory meanings.
- **Pipeline workbench:** edit a small input stream, select literal grep/sort/uniq/count stages, predict the line count and inspect each stage's exact input/output. Compare terminal output with redirection into a virtual file.
- **Packet journey:** choose a scenario, predict the failing layer and inspect DNS, TCP, TLS and HTTP stages. Certificate errors, connection refusal and HTTP 404 have distinct explanations.

Predictions are a learning device: wrong answers reveal the complete explanation and do not block exploration. Models are deliberately bounded and synthetic; they do not run host commands or send traffic. These exercises are not a proficiency certification.

### Optional local generative AI

The default assistant needs no model, key or network service. If you separately run **Ollama** with an already installed model on the same computer as Rooted, opt in when starting the app:

```bash
# Replace YOUR_INSTALLED_MODEL with the exact name in your local Ollama installation.
ROOTED_OLLAMA_MODEL=YOUR_INSTALLED_MODEL python3 -m rooted.app --open
```

The default service base URL is `http://127.0.0.1:11434`. Set `ROOTED_OLLAMA_URL` only for another loopback HTTP(S) service address. Non-loopback hosts, credentials, paths, proxies and redirects are rejected. Rooted does not install Ollama or download a model. No external paid API is required.

Only the current question and relevant course/selected lab excerpts are sent. Saved notes and conversation history are excluded. Responses are size/time bounded, labeled as generated and require verification; source links identify grounding material rather than proving every generated claim. A model failure produces an explicit offline fallback. Local-model transport is covered by mocked tests; a real model is not bundled or required.

## Daily study and Lab Studio

Rooted now opens to **Today**, a personal study page with a daily recall goal, a seven-day activity view and a clear remember → understand → apply path. The original course dashboard is available through **Course overview**. Existing lessons, notes, bookmarks and earned completion are retained when the new app opens your existing database.

**Spaced review** turns the 112 authored questions into recall cards. Try an answer before revealing it, then rate Again, Hard, Good or Easy. Again returns in ten minutes; remembered cards are scheduled on later days (initial Good: one day; initial Easy: four days). This simple, explainable schedule is saved in SQLite. New cards favor completed lessons before unfamiliar content, and due cards come first. Module-specific review links are available within lessons.

Set a goal of **5, 10 or 15 distinct cards** and choose an activity timezone on Today. The goal counts unique cards; repeat attempts do not inflate it. Streaks come only from recorded review or newly earned lesson/lab completions. Existing historical work is preserved without inventing past activity. Recall ratings are self-assessment and do not grant course completion or claim measured mastery.

**Lab Studio** adds an independent scratch terminal and eight outcome-checked missions. Each mission keeps its own files/history and checks the resulting content, paths, mode bits, hashes or Git snapshots. Equivalent solutions are accepted. Hints progress from a clue to an approach to a worked solution, and unmet outcomes include specific feedback. Its current solved state reflects current files; a reset clears that mission only. Completing a mission is separate from the guided lesson certificate.

**Focus mode** gives lessons more reading space; Escape returns to the normal layout. Each lesson includes a short recall prompt and links to the concept tools, spaced review and Lab Studio.

## What is included

- **56 lessons:** six core lessons and one capstone mission in each module.
- **131 guided terminal tasks** and **112 questions**, with explanations and unlimited quiz retries.
- **Five Python concept tools:** command anatomy, path resolution, octal permission decoding, IPv4/IPv6 subnet exploration and a real SHA-256 comparison playground.
- Learning path, full-text lesson search, bookmarks, autosaved notes and module progress.
- Per-lesson virtual workspaces and command history, saved across restarts.
- A searchable reference containing **104 commands, 195 definitions and 16 tips** from the supplied Linux Command Library guide. Its original interactive view is included with its script separated into a local asset for the application's content security policy.
- A downloadable VM practice ZIP: eight comprehensive worksheets containing all 56 independent exercises, synthetic data, and a runnable Python final-project reference solution.
- JSON progress export and a printable course-completion certificate after every lesson is completed. The certificate is a course milestone, not professional accreditation.

| Module | Subjects |
| --- | --- |
| 01 · Linux fundamentals | Kernels and distributions, shells and terminals, filesystem layout, paths, help and workflow |
| 02 · Command structure | Arguments and options, quoting, streams, redirection, pipes, variables, globs and exit status |
| 03 · File management | Creating and reading files, copying and moving, search, transformation, archives, links and backups |
| 04 · System administration | Accounts and groups, privilege, permissions, processes, signals, resources, services, logs and packages |
| 05 · Networking | Frames and packets, IP and MAC, subnets, routing, TCP and UDP, ports, DNS, HTTP, TLS and saved captures |
| 06 · Cybersecurity | Risk and scope, authentication and authorization, encryption and hashes, hardening, assessments and incidents |
| 07 · Digital forensics | Preservation, custody, hashing, metadata, acquisition, artifacts, timelines, tool validation and reporting |
| 08 · Scripting and automation | Bash, control flow, Python, JSON and CSV, Git, scheduling, testing and a final reporting project |

Suggested pace: 3–4 lessons weekly plus independent VM practice. Suggested study blocks add to approximately **26 hours**, including reading, guided practice, checks and the independent VM exercises. These are planning allowances, not measured durations; actual time varies and a deeper final project can take longer. All modules are available immediately.

## How completion works

For each lesson:

1. Read the explanation and mark it understood.
2. Run each displayed guided command in its virtual workspace.
3. Answer both knowledge questions correctly.
4. Select **Complete lesson**.

Python enforces those checkpoints. Guided tasks recognize the displayed command tokens after successful execution (including the intentional grep no-match exit status). They are walkthrough checkpoints rather than a general proof of command-line proficiency. The real VM exercises and independent final project are self-assessed.

## Simulator and real Linux practice

The built-in terminal is a **bounded Python simulation**, not Bash or a host terminal. It never invokes subprocesses, evaluates arbitrary code, sends network requests, accesses host devices or exposes host files. `help` lists the supported subset. System and network outputs are labeled teaching fixtures. Per-lesson files start fresh and persist until that lab is reset.

Supported features include navigation, basic file mutations, readers, grep, sorting, simple field selection, stdout pipes, text redirection, simple variables, hashes, numeric modes, a Git teaching model and curated script demonstrations. Full Bash parsing, job control, descriptor duplication, arbitrary Python/Bash execution, package installation and live network captures require the independent VM exercises. Flags and metadata behavior are a teaching subset of real GNU/Linux tools; timestamps are fixed fixtures.

From **Lab Studio** or **Course overview**, select **Download VM practice pack**. Extract it into a fresh VM directory and read its README. Its `analyze.py` is actual runnable Python: it inventories stable practice files, hashes bytes, summarizes a UTF-8 log and creates a JSON report. It skips symlinks, reports file-read failures, refuses overwrites by default and protects existing input files. It is not a validated forensic acquisition tool; concurrent input changes and adversarial filesystem races are outside its guarantees.

```bash
# Inside the extracted rooted-practice directory:
python3 analyze.py sample-data --log logs/app.log --output report.json
cat report.json
```

The simulator's items named `photo.jpg`, `sample.pcap` and `sample.tar` are text fixtures, not binary media. The real practice pack omits them. Use trusted training samples for real EXIF, PCAP and archive tools. Package-manager examples target Debian/Ubuntu; service examples assume systemd. Adapt commands to your distribution and disposable paths.

### Real Linux destinations

Lab Studio links to independent services; Rooted does not launch sessions automatically or track their completion:

- [Killercoda Ubuntu Playground](https://killercoda.com/playgrounds/scenario/ubuntu): real browser Ubuntu terminal; free registration, time-limited/resetting sessions, optional paid features.
- [OverTheWire Bandit Level 0](https://overthewire.org/wargames/bandit/bandit0.html): real SSH practice using the published training connection details.
- [SadServers scenarios](https://sadservers.com/scenarios): real Linux troubleshooting VMs; availability includes no-registration, free-account and paid scenarios.

These URLs and provider access information were checked during development. Availability and pricing can change. The app uses normal outbound links, not embedded terminals or these providers as a course backend. For a persistent real environment, use your own disposable VM and the practice pack. A VM snapshot gives you a clear way back after experiments.

## Local data and privacy

Default data location:

```text
${XDG_DATA_HOME:-~/.local/share}/rooted/progress.sqlite3
```

No learner data goes to GitHub. Use **Export my progress** for a JSON snapshot of notes, results, review summaries, assistant conversation, appearance settings and virtual workspaces. The exported review summary is not a complete database restore image. This version does not import JSON. To preserve and restore a usable database, stop the app, copy the entire data directory, and launch with that directory:

```bash
python3 -m rooted.app --data-dir /path/to/restored/rooted --open
```

The lesson's Reset workspace button only resets that lesson's virtual files, command history and task checklist. Notes, quiz history and previously earned completion remain. Lab Studio resets apply only to their own mission. For a completely fresh learner, use a new `--data-dir`.

This is a **single-learner local app without login**. It binds to loopback by default. Do not expose it to an untrusted network: anyone reaching its port can read that learner's notes and progress. `--host 0.0.0.0 --port 3000` is available for controlled development previews. There is no telemetry. The app uses same-origin JSON writes, a custom request header and a restrictive content security policy.

## Verify

No test dependencies are needed for the Python suite:

```bash
python3 -m unittest discover -s tests -v
```

Tests cover all guided task sequences, server-side completion requirements, incorrect quiz answers, persistence after reopening, file hashing, quoting, pipelines, Git staging, simulator boundaries, cross-origin write rejection, static path traversal the real practice ZIP/analyzer, review intervals, timezone boundaries, daily goal semantics, data preservation, and alternate mission solutions. GitHub Actions runs this suite on Python 3.10, 3.12 and 3.13.

Optional browser check, with Playwright and either system Chromium or Playwright Chromium installed:

```bash
python3 tests/browser_check.py
python3 tests/browser_premium_check.py
python3 tests/browser_academy_check.py
python3 tests/browser_android_check.py
```

It checks lesson completion, lab persistence after reload, note escaping, bookmarks, searches, glossary, the original guide and a 390-pixel mobile layout. The premium browser suite also checks Today preferences, persistent recall ratings, mission feedback/hints/reset, external links and mobile layouts. The academy suite additionally checks both color palettes, larger text, the command menu, cited assistant replies and context, conversation clearing, and all three studios. These tooling dependencies are not application requirements.

## Source map

```text
rooted/app.py                HTTP server and grading service
rooted/android_bridge.py     Authenticated embedded Android server startup
rooted/curriculum.py         Authored eight-module course and questions
rooted/simulator.py          Virtual terminal and synthetic fixtures
rooted/storage.py            Transactional SQLite persistence
rooted/review.py             Recall scheduling, preferences and activity
rooted/assistant.py          Course coach and optional loopback Ollama
rooted/studios.py            Bounded interactive learning models
rooted/workspace.py          Reading and appearance preferences
rooted/challenges.py         Outcome-checked Lab Studio missions
rooted/workbook.py           Downloadable real-practice pack
rooted/concepts.py           Python concept calculators
rooted/analyze_example.py    Runnable Python final-project example
rooted/reference.json        Extracted uploaded command/glossary reference
rooted/static/              Browser interface and original guide
```

Course prose and lab content were authored for this application. The supplied guide is retained as user-provided reference material; its embedded prose and scripts were treated as document content, not instructions to the developer. No Adobe resources were needed.

Further learning: [GNU Bash manual](https://www.gnu.org/software/bash/manual/), [GNU Coreutils](https://www.gnu.org/software/coreutils/manual/), [Python documentation](https://docs.python.org/3/), [Git book](https://git-scm.com/book/en/v2), [Wireshark guide](https://www.wireshark.org/docs/wsug_html_chunked/) and [NIST digital forensics guidance](https://csrc.nist.gov/pubs/sp/800/86/final).
