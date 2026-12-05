"""Stateless, bounded explanatory workbenches; no commands or traffic execute.

Each studio asks for a prediction before returning the calculated result. The
browser sends complete configurations, so experiments do not mutate lab data.
"""
import copy
import shlex

_PERMISSION_DEFAULTS = {
    "owner": {"read": True, "write": True, "execute": False},
    "group": {"read": True, "write": False, "execute": False},
    "other": {"read": False, "write": False, "execute": False},
}
_PIPELINE_DEFAULTS = {
    "input": "INFO start\nERROR timeout\nERROR disk full\nERROR timeout\nINFO retry\n",
    "filter": True, "pattern": "ERROR", "ignore_case": False,
    "invert": False, "sort": False, "unique": False, "count": False,
    "destination": "terminal",
}

_STEPS = [
    {
        "id": "dns", "title": "DNS", "role": "Find an address for a name",
        "layer": "Application-layer name resolution",
        "explanation": "A resolver looks up records for example.com. A successful A answer supplies an IPv4 address; it does not prove a web server is reachable. DNS can be cached and can use several transports, including encrypted ones.",
        "packet": "Illustrative question: example.com. IN A\nIllustrative answer: example.com. 300 IN A 192.0.2.80",
    },
    {
        "id": "tcp", "title": "TCP", "role": "Establish a transport connection",
        "layer": "Transport over routed IP packets",
        "explanation": "For this HTTPS-over-TCP example, the client opens a reliable byte-stream connection to port 443. SYN, SYN-ACK and ACK establish it. IP handles routing between networks; MAC addresses are used on individual local links. A port number is a convention, not proof of the application.",
        "packet": "192.0.2.10:49152 → 192.0.2.80:443  SYN\n192.0.2.80:443 → 192.0.2.10:49152  SYN-ACK\n192.0.2.10:49152 → 192.0.2.80:443  ACK",
    },
    {
        "id": "tls", "title": "TLS", "role": "Authenticate and protect the connection",
        "layer": "Secure channel used by HTTPS",
        "explanation": "The client validates the server certificate, including the intended hostname, and negotiates a protected channel. Encryption and integrity protect data in transit; they do not establish that a site's claims or application behavior are trustworthy. Disabling certificate checks removes an important identity check.",
        "packet": "Illustrative negotiation:\nClientHello (server name: example.com)\nServerHello + certificate validation\nProtected application-data channel",
    },
    {
        "id": "http", "title": "HTTP", "role": "Request and interpret a resource",
        "layer": "Application request and response",
        "explanation": "The application sends a method, target and headers, then interprets a status and response. An HTTP 404 means a server returned a not-found response; it is different from a name-resolution or TCP failure. The encrypted HTTP payload is not exposed merely by capturing packets.",
        "packet": "GET /learn HTTP/1.1\nHost: example.com\n\nHTTP/1.1 200 OK\nContent-Type: text/html",
    },
]
_SCENARIOS = {
    "healthy": {
        "title": "A successful request",
        "symptom": "The client receives HTTP 200 with the requested page.",
        "expected": "none", "failure_index": None,
        "outcomes": ["An A record supplies 192.0.2.80.", "The three-way handshake completes.", "The certificate validates for example.com.", "The server returns HTTP 200."],
        "explanation": "No failing layer is demonstrated. A successful request establishes this exchange worked at this time, not that every user or future request will succeed.",
    },
    "dns": {
        "title": "Name lookup fails",
        "symptom": "The resolver returns NXDOMAIN for the requested name. No destination IP is available from this lookup.",
        "expected": "dns", "failure_index": 0,
        "outcomes": ["The name lookup returns NXDOMAIN.", "Not attempted: this example has no resolved destination address.", "Not attempted: no TCP connection exists.", "Not attempted: no secure connection exists."],
        "explanation": "The first demonstrated issue is DNS name resolution. This result does not establish that a web server at some other address is down. Check the exact name, record and resolver context.",
    },
    "tcp": {
        "title": "Connection refused",
        "symptom": "Name resolution succeeds, but connecting to the destination's TCP port 443 receives a refusal.",
        "expected": "tcp", "failure_index": 1,
        "outcomes": ["An A record supplies 192.0.2.80.", "The TCP connection is refused; no byte stream is established.", "Not attempted: TCP did not connect.", "Not attempted: no secure connection exists."],
        "explanation": "The demonstrated issue is transport connection establishment. A refusal can reflect a closed listener or rejecting policy; it is not an HTTP error response. Name resolution already succeeded in this scenario.",
    },
    "tls": {
        "title": "Certificate identity fails",
        "symptom": "TCP connects, but certificate validation reports that the certificate does not match example.com.",
        "expected": "tls", "failure_index": 2,
        "outcomes": ["An A record supplies 192.0.2.80.", "The three-way handshake completes.", "Certificate hostname validation fails.", "Not sent: the client stops before its HTTP request."],
        "explanation": "The failure is TLS endpoint identity validation. DNS and TCP success do not replace it. Investigate the hostname, certificate and server configuration rather than disabling validation as a routine fix.",
    },
    "http": {
        "title": "The requested page is missing",
        "symptom": "The client validates TLS and receives HTTP 404 Not Found for /learn.",
        "expected": "http", "failure_index": None,
        "outcomes": ["An A record supplies 192.0.2.80.", "The three-way handshake completes.", "The certificate validates for example.com.", "The server returns HTTP 404: the requested resource was not found."],
        "explanation": "The symptom is an HTTP application response. The exchange reached the server and returned a status; treating a 404 as DNS failure or broken TCP would investigate the wrong layer.",
    },
}


def studio_manifest():
    """Metadata and initial configurations for the browser workbenches."""
    return {
        "studios": [
            {"id": "permissions", "title": "Permission workbench", "module": "administration",
             "description": "Toggle access bits, predict the mode, then compare file and directory behavior.",
             "defaults": {"resource": "file", "permissions": copy.deepcopy(_PERMISSION_DEFAULTS)}},
            {"id": "pipeline", "title": "Pipeline workbench", "module": "structure",
             "description": "Edit a tiny log and inspect how each selected text stage changes the stream.",
             "defaults": copy.deepcopy(_PIPELINE_DEFAULTS)},
            {"id": "network", "title": "Packet journey", "module": "networking",
             "description": "Walk through DNS, TCP, TLS and HTTP, then locate the layer behind a symptom.",
             "defaults": {"scenario": "healthy", "step": "dns"}},
        ],
        "scenarios": [{"id": key, "title": value["title"], "symptom": value["symptom"]} for key, value in _SCENARIOS.items()],
        "network_steps": [{key: step[key] for key in ("id", "title", "role", "layer", "explanation")} for step in _STEPS],
        "environment_note": "All workbenches use bounded Python calculations and synthetic examples. They execute no host commands and send no traffic.",
    }


def _text(body, key, default="", limit=4096):
    value = body.get(key, default)
    if not isinstance(value, str) or len(value) > limit or "\x00" in value:
        raise ValueError(f"{key} must be text up to {limit} characters without NUL bytes")
    return value


def _boolean(body, key, default=False):
    value = body.get(key, default)
    if type(value) is not bool:
        raise ValueError(f"{key} must be true or false")
    return value


def _permissions(body):
    resource = body.get("resource", "file")
    if resource not in ("file", "directory"):
        raise ValueError("Choose a file or directory")
    permissions = body.get("permissions", _PERMISSION_DEFAULTS)
    if not isinstance(permissions, dict) or set(permissions) != {"owner", "group", "other"}:
        raise ValueError("Provide owner, group and other permission groups")
    rows = []
    mode = ""
    symbolic = "d" if resource == "directory" else "-"
    for group in ("owner", "group", "other"):
        rights = permissions[group]
        if not isinstance(rights, dict) or set(rights) != {"read", "write", "execute"} or any(type(v) is not bool for v in rights.values()):
            raise ValueError("Each permission group needs read, write and execute booleans")
        digit = sum(value for name, value in (("read", 4), ("write", 2), ("execute", 1)) if rights[name])
        letters = "".join(letter if rights[name] else "-" for name, letter in (("read", "r"), ("write", "w"), ("execute", "x")))
        mode += str(digit)
        symbolic += letters
        if resource == "file":
            actions = [label for name, label in (("read", "read content"), ("write", "modify content"), ("execute", "attempt program execution")) if rights[name]]
        else:
            actions = []
            if rights["read"]:
                actions.append("list entry names")
            if rights["execute"]:
                actions.append("traverse / look up known entries")
            if rights["write"] and rights["execute"]:
                actions.append("create or remove entries, subject to other controls")
            elif rights["write"]:
                actions.append("write bit alone is insufficient for normal entry changes without traversal")
        rows.append({"group": group, "digit": digit, "symbolic": letters, "actions": actions or ["no basic access bits granted"]})
    explanation = "Read = 4, write = 2, execute = 1. Add the selected values separately for owner, group and other."
    result = {
        "resource": resource, "mode": mode, "symbolic": symbolic, "command": f"chmod {mode} practice-item",
        "groups": rows, "explanation": explanation,
        "caveat": "These are basic discretionary mode bits, not a complete effective-access decision. ACLs, privileged identities, mount options and security modules can add rules. File deletion depends mainly on the containing directory's permissions, with additional restrictions such as the sticky bit.",
        "resource_explanation": "For a regular file, r/w/x concern reading bytes, modifying bytes and attempting execution. Execute bits do not make arbitrary bytes a valid executable." if resource == "file" else
            "For a directory, read lists names, execute permits traversal, and changing entries generally needs both write and execute. A read-only file can still be removed when its containing directory permits it.",
    }
    question = {"prompt": "Predict the three-digit octal mode produced by your selected bits.", "type": "mode", "label": "Your predicted mode", "placeholder": "For example, 640"}
    return question, result, mode, explanation


def _records(text):
    # GNU text tools separate records on LF, not on every Unicode line separator.
    if not text:
        return []
    rows = text.split("\n")
    return rows[:-1] if text.endswith("\n") else rows


def _pipeline(body):
    config = {key: _boolean(body, key, _PIPELINE_DEFAULTS[key]) for key in ("filter", "ignore_case", "invert", "sort", "unique", "count")}
    source = _text(body, "input", _PIPELINE_DEFAULTS["input"], limit=8000)
    if len(_records(source)) > 200:
        raise ValueError("Keep this teaching input to at most 200 records")
    pattern = _text(body, "pattern", "ERROR", limit=128)
    destination = body.get("destination", "terminal")
    if destination not in ("terminal", "file"):
        raise ValueError("Choose terminal output or the virtual report file")
    current = source
    stages = []
    commands = ["cat input.txt"]

    def add_stage(key, title, command, explanation, output):
        nonlocal current
        stages.append({"id": key, "title": title, "command": command, "explanation": explanation,
                       "input": current, "output": output,
                       "input_newlines": current.count("\n"), "output_newlines": output.count("\n"),
                       "input_bytes": len(current.encode("utf-8")), "output_bytes": len(output.encode("utf-8"))})
        current = output
        commands.append(command)

    stages.append({"id": "source", "title": "Input text", "command": "cat input.txt",
                   "explanation": "The editor supplies the exact input text, including any final newline. input.txt is a teaching name; no host file is read.",
                   "input": source, "output": source, "input_newlines": source.count("\n"), "output_newlines": source.count("\n"),
                   "input_bytes": len(source.encode("utf-8")), "output_bytes": len(source.encode("utf-8"))})
    if config["filter"]:
        needle = pattern.casefold() if config["ignore_case"] else pattern
        rows = []
        for line in _records(current):
            found = needle in (line.casefold() if config["ignore_case"] else line)
            if found != config["invert"]:
                rows.append(line)
        flags = "-F" + ("i" if config["ignore_case"] else "") + ("v" if config["invert"] else "")
        add_stage("filter", "Select matching records", "grep " + flags + " -- " + shlex.quote(pattern),
                  "This stage uses literal substring matching, like grep -F, rather than regular expressions. Matching output records are newline-terminated; -v selects nonmatching records.",
                  "".join(line + "\n" for line in rows))
    if config["sort"]:
        add_stage("sort", "Put records in order", "sort",
                  "Sorting brings equal records together. This bounded workbench uses Unicode code-point order for a stable result; real sort order can depend on locale.",
                  "".join(line + "\n" for line in sorted(_records(current))))
    if config["unique"]:
        unique_rows = []
        for line in _records(current):
            if not unique_rows or line != unique_rows[-1]:
                unique_rows.append(line)
        add_stage("unique", "Remove adjacent duplicates", "uniq",
                  "uniq removes adjacent equal records. It does not remove repeated values separated by other records; sorting first changes that relationship.",
                  "".join(line + "\n" for line in unique_rows))
    expected = current.count("\n")
    if config["count"]:
        add_stage("count", "Count newline characters", "wc -l",
                  "wc -l counts newline bytes, not semantic records or nonempty lines. An unterminated final record is not an additional newline.", str(expected) + "\n")
    final = current
    command = " | ".join(commands) + (" > report.txt" if destination == "file" else "")
    result = {
        "command": command, "stages": stages, "final_output": final, "wc_count": expected,
        "destination": destination, "terminal_output": final if destination == "terminal" else "",
        "virtual_file": {"name": "report.txt", "contents": final} if destination == "file" else None,
        "explanation": "A pipe (|) feeds one command's standard output into the next command's standard input. Redirection (>) opens a file for output and overwrites its previous content; it does not start another processing stage. Here report.txt is a visual model only, not a saved lab or host file.",
        "caveat": "This is a deterministic text teaching subset, not Bash or a complete GNU tool implementation. Text matching uses Python Unicode case folding when case is ignored. No input is interpreted as shell code, and nothing is executed.",
    }
    question = {"prompt": "Predict how many newline characters wc -l would count after your selected text stages (before an optional count stage).", "type": "number", "label": "Your predicted newline count", "placeholder": "For example, 2"}
    return question, result, str(expected), "After the selected transformations, the stream contains " + str(expected) + " newline character" + ("." if expected == 1 else "s.")


def _network(body):
    scenario_id = body.get("scenario", "healthy")
    step_id = body.get("step", "dns")
    if not isinstance(scenario_id, str) or not isinstance(step_id, str) or scenario_id not in _SCENARIOS or step_id not in {step["id"] for step in _STEPS}:
        raise ValueError("Choose a known request scenario and journey step")
    scenario = _SCENARIOS[scenario_id]
    steps = []
    failure = scenario["failure_index"]
    for index, template in enumerate(_STEPS):
        attempted = failure is None or index <= failure
        status = "blocked" if not attempted else "failed" if index == failure else "responded" if scenario_id == "http" and template["id"] == "http" else "complete"
        packet = template["packet"]
        if not attempted:
            packet = "No packets for this step are modeled because an earlier prerequisite failed."
        elif index == failure:
            packet = {"dns": "DNS response: NXDOMAIN\nNo A answer is returned in this scenario.",
                      "tcp": "Client sends SYN to 192.0.2.80:443\nPeer or rejecting policy returns a refusal (RST).",
                      "tls": "TCP is connected.\nCertificate hostname does not match example.com.\nClient stops certificate validation."}[scenario_id]
        elif scenario_id == "http" and template["id"] == "http":
            packet = "GET /learn HTTP/1.1\nHost: example.com\n\nHTTP/1.1 404 Not Found"
        steps.append({**template, "attempted": attempted, "status": status,
                      "outcome": scenario["outcomes"][index], "packet": packet})
    result = {
        "scenario": scenario_id, "scenario_title": scenario["title"], "symptom": scenario["symptom"],
        "selected_step": step_id, "steps": steps,
        "explanation": scenario["explanation"],
        "caveat": "This synthetic journey shows one illustrative HTTPS-over-TCP exchange. DNS answers can be cached, connections can be reused, and HTTP/3 uses QUIC over UDP. It is not a live packet capture, network probe or universal sequence for every web request.",
    }
    question = {"prompt": "Which layer best explains this reported symptom? " + scenario["symptom"], "type": "choice", "label": "Your predicted layer",
                "choices": [{"value": key, "label": label} for key, label in (("dns", "DNS name resolution"), ("tcp", "TCP connection"), ("tls", "TLS validation"), ("http", "HTTP response"), ("none", "No failing layer demonstrated"))]}
    return question, result, scenario["expected"], scenario["explanation"]


def studio_action(body):
    """Calculate one experiment, revealing its outputs only after a prediction."""
    if not isinstance(body, dict):
        raise ValueError("Expected a studio configuration object")
    studio = body.get("studio")
    action = body.get("action", "preview")
    if action not in ("preview", "predict"):
        raise ValueError("Choose preview or predict")
    if studio == "permissions":
        question, result, expected, explanation = _permissions(body)
    elif studio == "pipeline":
        question, result, expected, explanation = _pipeline(body)
    elif studio == "network":
        question, result, expected, explanation = _network(body)
    else:
        raise ValueError("Choose a known explanatory studio")
    response = {"studio": studio, "question": question, "revealed": False, "result": None, "prediction": None}
    if action == "preview":
        return response
    prediction = _text(body, "prediction", limit=32).strip()
    if question["type"] == "mode":
        if len(prediction) != 3 or any(char not in "01234567" for char in prediction):
            raise ValueError("Predict a three-digit octal mode, for example 640")
    elif question["type"] == "number":
        if not prediction or not prediction.isascii() or not prediction.isdecimal() or len(prediction) > 8:
            raise ValueError("Predict a nonnegative whole-number count")
        prediction = str(int(prediction))
    elif prediction not in {choice["value"] for choice in question["choices"]}:
        raise ValueError("Choose one of the prediction answers")
    response.update(revealed=True, result=result,
                    prediction={"answer": prediction, "expected": expected, "correct": prediction == expected, "explanation": explanation})
    return response
