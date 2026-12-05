"""Persistent, outcome-checked virtual Lab Studio missions.

The simulator owns every file and process in these missions. This module never
runs host commands, opens network connections, or evaluates learner code.
"""
from datetime import datetime, timezone
import hashlib
import json
import posixpath

from .simulator import HOME, SEEDS, Terminal, initial_state


def _objective(key, text):
    return {"id": key, "text": text}


MISSIONS = [
    {
        "id": "playground", "title": "Open terminal playground", "module": None,
        "description": "Experiment with navigation, files, pipes and the teaching fixtures in a workspace of your own. Type help to discover supported commands.",
        "difficulty": "Explore", "minutes": 0, "objectives": [],
        "hints": [
            "Start by checking where you are and listing the files around you.",
            "Try pwd, ls and cat notes.txt. The help command lists this simulator's supported subset.",
            "Create a disposable copy with cp notes.txt experiment.txt, then inspect it with cat experiment.txt.",
        ],
        "memory_tip": "Predict, run, inspect: every command should answer a question.",
    },
    {
        "id": "wayfinding", "title": "Find your bearings", "module": "fundamentals",
        "description": "Create a fieldnotes directory in your home. Navigate to the case directory and record its absolute location in fieldnotes/location.txt. Finish inside the case directory.",
        "difficulty": "Foundation", "minutes": 5,
        "objectives": [
            _objective("directory", "Create /home/learner/fieldnotes."),
            _objective("location", "Save the absolute case-directory path in fieldnotes/location.txt."),
            _objective("position", "Finish with /home/learner/case as your working directory."),
        ],
        "hints": [
            "A directory is a container; your working directory is where relative paths begin.",
            "Create the notes directory from home. After entering case, pwd prints the value you need; redirect that output to a file in the sibling directory.",
            "From home: mkdir fieldnotes, then cd case, then pwd > ../fieldnotes/location.txt. Run each command separately.",
        ],
        "memory_tip": "pwd tells you where; cd changes where; ls shows what is there.",
    },
    {
        "id": "streams", "title": "Turn a noisy log into a report", "module": "structure",
        "description": "Keep logs/app.log intact. Create errors.txt containing only its ERROR lines, and error-count.txt containing the number of those lines.",
        "difficulty": "Foundation", "minutes": 7,
        "objectives": [
            _objective("report", "Save exactly the two ERROR records to errors.txt."),
            _objective("count", "Save the error-line count to error-count.txt."),
            _objective("source", "Preserve the original application log."),
        ],
        "hints": [
            "One tool selects matching lines; another counts lines. Redirection writes their output.",
            "grep selects ERROR records. Use > to create the report, then feed that report into wc -l.",
            "From home: grep ERROR logs/app.log > errors.txt, then wc -l errors.txt > error-count.txt. A cat/grep pipeline is another valid approach.",
        ],
        "memory_tip": "A pipe passes output onward; > saves output to a named file.",
    },
    {
        "id": "casework", "title": "Organize a working case", "module": "files",
        "description": "Create project/input and project/reports. Put an unchanged copy of notes.txt in project/input/notes.txt. Save the sorted, unique names from names.txt in project/reports/names.txt.",
        "difficulty": "Foundation", "minutes": 8,
        "objectives": [
            _objective("folders", "Create both project/input and project/reports."),
            _objective("copy", "Place an unchanged notes copy at project/input/notes.txt."),
            _objective("names", "Create a report containing Ada, Grace and Linus, in that order, once each."),
            _objective("source", "Leave the original notes and names unchanged."),
        ],
        "hints": [
            "Keep source material separate from the reports you derive from it.",
            "mkdir -p can create the nested folders. Copy notes; sort names before removing adjacent duplicates.",
            "From home: mkdir -p project/input project/reports; cp notes.txt project/input/notes.txt; sort names.txt | uniq > project/reports/names.txt. Enter these as separate commands.",
        ],
        "memory_tip": "find locates paths; grep searches contents; sort puts equal records together for uniq.",
    },
    {
        "id": "permissions", "title": "Triage a shared workspace", "module": "administration",
        "description": "Make notes.txt readable and writable only by its owner. Set case/evidence.txt to owner read/write plus group read. Gracefully stop the simulated worker with PID 120 without changing file contents.",
        "difficulty": "Applied", "minutes": 8,
        "objectives": [
            _objective("private", "Set notes.txt to owner read/write only (600)."),
            _objective("group", "Set case/evidence.txt to owner read/write and group read (640)."),
            _objective("worker", "Stop the simulated training worker gracefully."),
            _objective("contents", "Keep both files' original contents unchanged."),
        ],
        "hints": [
            "Read is 4, write is 2, execute is 1. Mode changes and content changes are different operations.",
            "Use chmod with three digits. Inspect the process table before signaling the training worker.",
            "From home: chmod 600 notes.txt; chmod 640 case/evidence.txt; ps -ef; kill -TERM 120. Run each separately; the PID is a virtual teaching process.",
        ],
        "memory_tip": "600 is private owner read/write; 640 adds group read. TERM asks a process to stop.",
    },
    {
        "id": "network-map", "title": "Build a connection snapshot", "module": "networking",
        "description": "Collect the simulated interface address, default route, listening sockets and example.com DNS answer into one file named network.txt. This mission reads fixed teaching fixtures and sends no traffic.",
        "difficulty": "Applied", "minutes": 8,
        "objectives": [
            _objective("address", "Record the interface address and prefix 192.0.2.10/24."),
            _objective("route", "Record the default next hop 192.0.2.1."),
            _objective("socket", "Record the listening SSH endpoint 0.0.0.0:22."),
            _objective("dns", "Record the simulated example.com A answer, 192.0.2.80."),
        ],
        "hints": [
            "Separate local addressing, routing, listening services and name resolution. Each tool answers one question.",
            "ip addr shows addresses; ip route shows next hops; ss -tuln shows listeners; dig example.com shows the DNS fixture. Append after the first write.",
            "From home: ip addr > network.txt; ip route >> network.txt; ss -tuln >> network.txt; dig example.com >> network.txt. Run separately. Using > on every line would erase earlier observations.",
        ],
        "memory_tip": "Address, route, name, service: test one layer at a time.",
    },
    {
        "id": "hardening", "title": "Leave a defensible security review", "module": "security",
        "description": "Create a security folder. Save a copy of the authorized scope as security/scope.txt, collect only the failed-login records in security/failed-logins.txt, and restrict notes.txt to owner read/write.",
        "difficulty": "Applied", "minutes": 8,
        "objectives": [
            _objective("scope", "Preserve the scope text in security/scope.txt."),
            _objective("events", "Save exactly the two failed-login records to security/failed-logins.txt."),
            _objective("mode", "Restrict notes.txt to mode 600."),
            _objective("source", "Keep the original scope and authentication log unchanged."),
        ],
        "hints": [
            "Scope defines what you may assess. An authentication event is an observation, not proof of who acted.",
            "Make a folder, copy the scope, filter the auth log for Failed, then change the notes mode.",
            "From home: mkdir security; cp case/scope.txt security/scope.txt; grep Failed logs/auth.log > security/failed-logins.txt; chmod 600 notes.txt. Run separately.",
        ],
        "memory_tip": "Authentication asks who; authorization asks what they may do. Evidence needs context.",
    },
    {
        "id": "evidence", "title": "Preserve and verify an evidence copy", "module": "forensics",
        "description": "Keep case/evidence.txt unchanged, make a byte-identical case/working.txt copy, and create case/checksums.txt containing SHA-256 entries for both files.",
        "difficulty": "Applied", "minutes": 10,
        "objectives": [
            _objective("source", "Preserve the original evidence bytes."),
            _objective("copy", "Create a matching case/working.txt copy."),
            _objective("manifest", "Record valid SHA-256 entries naming both the source and the working copy."),
        ],
        "hints": [
            "Hash content bytes, preserve originals, and connect each digest to a named item.",
            "Copy the item before hashing. sha256sum can accept two input paths; redirect its output to a separate manifest.",
            "From home: cp case/evidence.txt case/working.txt; sha256sum case/evidence.txt case/working.txt > case/checksums.txt. Run separately, then inspect the manifest.",
        ],
        "memory_tip": "A hash supports integrity; custody and source records establish handling context.",
    },
    {
        "id": "automation", "title": "Deliver a versioned report", "module": "automation",
        "description": "Use the bundled analyzer demonstration to produce report.json, then record that exact report in a virtual Git commit. The analyzer is a curated simulation; use the VM practice pack for real Python execution.",
        "difficulty": "Applied", "minutes": 10,
        "objectives": [
            _objective("report", "Create valid JSON reporting schema version 1, five log lines and two errors."),
            _objective("repository", "Initialize a virtual repository in your home workspace."),
            _objective("commit", "Commit the same report content that is currently saved on disk."),
        ],
        "hints": [
            "A report should have a predictable structure. A commit captures staged content, not later edits.",
            "Read scripts/analyze.py, run its curated demo, inspect report.json, then initialize Git, stage the report and commit it.",
            "From home: python3 scripts/analyze.py; git init; git add report.json; git commit -m \"Add verified report\". Run separately and inspect git log --oneline.",
        ],
        "memory_tip": "Working tree → staging index → commit. Verify output before preserving the snapshot.",
    },
]
BY_MISSION = {mission["id"]: mission for mission in MISSIONS}

# Checked with an HTTP request during development; external services set their own
# access requirements. Neither is contacted by the learner application's runtime.
EXTERNAL_LABS = [
    {
        "title": "OverTheWire · Bandit", "url": "https://overthewire.org/wargames/bandit/",
        "description": "A real remote Linux command-line wargame, designed for absolute beginners.",
        "access": "Uses an SSH client and the training connection details published by the provider.",
        "focus": "Navigation, files, text search, permissions and SSH",
    },
    {
        "title": "Killercoda · Linux playgrounds", "url": "https://killercoda.com/linux",
        "description": "Browser-based Linux environments and guided terminal scenarios.",
        "access": "The provider may require sign-in and impose session or usage limits.",
        "focus": "Real Linux terminal practice in a temporary browser environment",
    },
]


def _now():
    return datetime.now(timezone.utc).isoformat()


def _ensure_table(db):
    db.execute("CREATE TABLE IF NOT EXISTS lab_studio (id TEXT PRIMARY KEY, data TEXT NOT NULL)")


def _new_state():
    return {
        "lab": initial_state(), "hints_used": 0, "commands_run": 0,
        "check_attempts": 0, "earned_at": None, "last_checked_at": None,
    }


def _seed(name):
    return SEEDS[name]


def _file(lab, name):
    return lab["files"].get(HOME + "/" + name)


def _intact(lab, names):
    return all(_file(lab, name) == _seed(name) for name in names)


def _matching_manifest(lab):
    """Require named digests for the current source and copy, not a digest substring."""
    source = _file(lab, "case/evidence.txt")
    copy = _file(lab, "case/working.txt")
    manifest = _file(lab, "case/checksums.txt")
    if source is None or copy is None or not manifest:
        return False
    expected = {"evidence.txt": hashlib.sha256(source.encode()).hexdigest(),
                "working.txt": hashlib.sha256(copy.encode()).hexdigest()}
    entries = {}
    for line in manifest.splitlines():
        parts = line.split(maxsplit=1)
        if len(parts) == 2:
            name = posixpath.basename(parts[1].lstrip(" *"))
            if name in expected:
                entries[name] = parts[0].lower()
    return all(entries.get(name) == digest for name, digest in expected.items())


def _valid_report(lab):
    text = _file(lab, "report.json")
    try:
        data = json.loads(text) if text is not None else None
    except (ValueError, TypeError):
        return False
    return (isinstance(data, dict) and type(data.get("schema_version")) is int
            and data["schema_version"] == 1 and data.get("input") == "logs/app.log"
            and type(data.get("lines")) is int and data["lines"] == 5
            and type(data.get("errors")) is int and data["errors"] == 2)


def _checks(mission, state):
    lab = state["lab"]
    mid = mission["id"]
    results = {}
    if mid == "wayfinding":
        results = {
            "directory": HOME + "/fieldnotes" in lab["dirs"],
            "location": (_file(lab, "fieldnotes/location.txt") or "").strip() == HOME + "/case",
            "position": lab["cwd"] == HOME + "/case",
        }
    elif mid == "streams":
        expected = "".join(line for line in _seed("logs/app.log").splitlines(keepends=True) if "ERROR" in line)
        results = {"report": _file(lab, "errors.txt") == expected,
                   "count": (_file(lab, "error-count.txt") or "").strip() == "2",
                   "source": _intact(lab, ["logs/app.log"])}
    elif mid == "casework":
        results = {
            "folders": all(HOME + "/" + path in lab["dirs"] for path in ["project/input", "project/reports"]),
            "copy": _file(lab, "project/input/notes.txt") == _seed("notes.txt"),
            "names": (_file(lab, "project/reports/names.txt") or "").splitlines() == ["Ada", "Grace", "Linus"],
            "source": _intact(lab, ["notes.txt", "names.txt"]),
        }
    elif mid == "permissions":
        results = {
            "private": HOME + "/notes.txt" in lab["files"] and lab["modes"].get(HOME + "/notes.txt", "644") == "600",
            "group": HOME + "/case/evidence.txt" in lab["files"] and lab["modes"].get(HOME + "/case/evidence.txt", "644") == "640",
            "worker": lab["worker"] is False,
            "contents": _intact(lab, ["notes.txt", "case/evidence.txt"]),
        }
    elif mid == "network-map":
        report = _file(lab, "network.txt") or ""
        results = {"address": "192.0.2.10/24" in report,
                   "route": "default via 192.0.2.1" in report,
                   "socket": "0.0.0.0:22" in report,
                   "dns": any("example.com." in line and " IN A 192.0.2.80" in line for line in report.splitlines())}
    elif mid == "hardening":
        expected = "".join(line for line in _seed("logs/auth.log").splitlines(keepends=True) if "Failed" in line)
        results = {"scope": _file(lab, "security/scope.txt") == _seed("case/scope.txt"),
                   "events": _file(lab, "security/failed-logins.txt") == expected,
                   "mode": HOME + "/notes.txt" in lab["files"] and lab["modes"].get(HOME + "/notes.txt", "644") == "600",
                   "source": _intact(lab, ["case/scope.txt", "logs/auth.log"])}
    elif mid == "evidence":
        results = {"source": _intact(lab, ["case/evidence.txt"]),
                   "copy": _file(lab, "case/working.txt") == _seed("case/evidence.txt"),
                   "manifest": _matching_manifest(lab)}
    elif mid == "automation":
        git = lab.get("git")
        root_repository = bool(git and git.get("root") == HOME)
        snapshot = git["commits"][-1].get("snapshot", {}) if root_repository and git.get("commits") else {}
        report = _file(lab, "report.json")
        results = {"report": _valid_report(lab), "repository": root_repository,
                   "commit": report is not None and snapshot.get(HOME + "/report.json") == report and _valid_report(lab)}
    feedback = {
        "wayfinding": {
            "directory": "The fieldnotes directory is missing from your home. Check where relative paths begin.",
            "location": "fieldnotes/location.txt should contain /home/learner/case. Check its path and contents.",
            "position": "Your current working directory is not /home/learner/case. A file listing does not navigate there.",
        },
        "streams": {
            "report": "errors.txt is missing or differs from the two original ERROR lines. Exclude INFO records and extra headings.",
            "count": "error-count.txt should contain the number 2, without an added filename or explanation.",
            "source": "logs/app.log has changed or is missing. A reset restores this mission's original data.",
        },
        "casework": {
            "folders": "Both project/input and project/reports must be directories inside your home.",
            "copy": "The input copy is missing or its content differs from the original notes fixture.",
            "names": "The names report should contain three lines: Ada, Grace, Linus, with no duplicates or counts.",
            "source": "The source notes or names have changed. Derived reports should leave their inputs intact.",
        },
        "permissions": {
            "private": "notes.txt must exist with mode 600; changing its content does not change its permission bits.",
            "group": "case/evidence.txt must exist with mode 640: owner read/write, group read, no other access bits.",
            "worker": "The simulated worker is still running. Inspect its identity before requesting graceful termination.",
            "contents": "A file's content changed or disappeared. Permission changes should preserve the original bytes.",
        },
        "network-map": {
            "address": "network.txt does not yet include the lab interface address with its /24 prefix.",
            "route": "network.txt does not yet include the default next hop. Append observations to avoid erasing earlier ones.",
            "socket": "network.txt does not yet include the listening SSH endpoint. A port alone is not the complete endpoint.",
            "dns": "network.txt needs the example.com A-record answer, including its documentation address.",
        },
        "hardening": {
            "scope": "security/scope.txt must contain an unchanged copy of the authorized scope.",
            "events": "The failed-login report must contain both Failed records, without the Accepted event.",
            "mode": "notes.txt is not yet owner read/write only. Inspect and set its mode bits.",
            "source": "The source scope or auth log changed. Preserve those sources while creating review outputs.",
        },
        "evidence": {
            "source": "The original evidence item changed or is missing. A reset restores the synthetic source.",
            "copy": "case/working.txt must contain exactly the original evidence bytes.",
            "manifest": "The checksum manifest needs a correct named SHA-256 entry for both evidence.txt and working.txt.",
        },
        "automation": {
            "report": "report.json must be valid JSON with schema_version 1, input logs/app.log, lines 5 and errors 2.",
            "repository": "Initialize the virtual repository from /home/learner, not from a nested directory.",
            "commit": "The latest commit must include the report bytes currently on disk. Stage and commit again after editing.",
        },
    }
    return [{**objective, "passed": bool(results.get(objective["id"])),
             "feedback": "Verified in your current workspace." if results.get(objective["id"]) else
                 feedback.get(mid, {}).get(objective["id"], "Not yet verified. Inspect the requested outcome and try again.")}
            for objective in mission["objectives"]]


def _public_state(mission, state):
    lab = state["lab"]
    checks = _checks(mission, state)
    passed = bool(checks) and all(check["passed"] for check in checks)
    return {
        "cwd": lab["cwd"], "history": list(lab["history"]),
        "transcript": [{**entry, "output": entry["output"][:6000]} for entry in lab["transcript"][-40:]],
        "passed": passed, "checks": checks, "hints_used": state["hints_used"],
        "revealed_hints": mission["hints"][:state["hints_used"]],
        "commands_run": state["commands_run"], "check_attempts": state["check_attempts"],
        "earned_at": state["earned_at"], "last_checked_at": state["last_checked_at"],
        "files": [{"path": path, "bytes": len(value.encode()), "mode": lab["modes"].get(path, "644")}
                  for path, value in sorted(lab["files"].items())],
        "directories": list(lab["dirs"]),
    }


def labs_snapshot(store):
    """Return mission briefs and saved states; merely viewing creates no progress."""
    with store.connect() as db:
        _ensure_table(db)
        records = {mid: json.loads(data) for mid, data in db.execute("SELECT id, data FROM lab_studio")}
    return {
        "missions": [dict(mission, runtime="simulated") for mission in MISSIONS],
        "states": {mission["id"]: _public_state(mission, records.get(mission["id"], _new_state())) for mission in MISSIONS},
        "external_labs": [dict(lab) for lab in EXTERNAL_LABS],
        "environment_note": "Built-in labs are a Python simulation. System/network output is synthetic; no host commands or traffic run. Use the VM pack or an external provider for real Linux practice.",
    }


def lab_action(store, body):
    """Apply one transactional command/check/hint/reset to an isolated mission."""
    if not isinstance(body, dict):
        raise ValueError("Expected an action object")
    mid = body.get("mission_id")
    if not isinstance(mid, str) or mid not in BY_MISSION:
        raise ValueError("Choose a known Lab Studio mission")
    action = body.get("action")
    if action not in ("command", "check", "hint", "reset"):
        raise ValueError("Choose command, check, hint or reset")
    command = body.get("command")
    if action == "command" and (not isinstance(command, str) or not command.strip() or len(command) > 4096):
        raise ValueError("Enter a nonempty command under 4096 characters")
    mission = BY_MISSION[mid]
    with store.connect() as db:
        _ensure_table(db)
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT data FROM lab_studio WHERE id=?", (mid,)).fetchone()
        state = json.loads(row[0]) if row else _new_state()
        result = {}
        if action == "reset":
            state = _new_state()
            result = {"feedback": "Fresh virtual workspace ready. This reset does not change your lesson progress or notes."}
        elif action == "command":
            result = Terminal(state["lab"]).run(command)
            state["commands_run"] += 1
        elif action == "hint":
            index = min(state["hints_used"], len(mission["hints"]) - 1)
            state["hints_used"] = min(len(mission["hints"]), state["hints_used"] + 1)
            result = {"hint": mission["hints"][index], "index": index,
                      "remaining": len(mission["hints"]) - state["hints_used"]}
        elif action == "check":
            state["check_attempts"] += 1
            state["last_checked_at"] = _now()
        public = _public_state(mission, state)
        if public["passed"] and not state["earned_at"]:
            state["earned_at"] = _now()
            public["earned_at"] = state["earned_at"]
        if action == "check":
            result = {
                "passed": public["passed"], "checks": public["checks"],
                "feedback": "Mission complete. Every requested outcome is verified." if public["passed"] else
                    ("Free practice has no completion checklist. Explore at your own pace." if mid == "playground" else
                     "Keep going. Your checklist shows what is verified and what still needs work."),
            }
        db.execute("INSERT INTO lab_studio VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET data=excluded.data", (mid, json.dumps(state)))
    return {"state": public, "result": result}
