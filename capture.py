"""Collect public replies and optional in-memory file operations."""
import json
import uuid

from client import Filtered, function
from protocol import TEMPLATES, load_templates, validate_review


def plan(task, language, client):
    dialogue, review = load_templates(language, task)
    history = [{"role": "system", "content": dialogue["system"]}]
    rows = []
    for node, fixed in dialogue["turns"].items():
        if node == "8":
            return rows, history, fixed
        replies = []
        prompt = fixed
        for attempt in (1, 2):
            history.append({"role": "user", "content": prompt})
            response = client("teacher", history)
            history.append(response)
            replies.append(response["content"])
            packet = {"fixed_prompt": fixed, "teacher_output": replies}
            decision = client("reviewer", [
                {"role": "system", "content": review["system"]},
                {"role": "user", "content": json.dumps(packet, ensure_ascii=False)}])
            review_data = validate_review(json.loads(decision["content"]), fixed)
            rows.append(dict(node=node, attempt=attempt, public=replies[-1], review=review_data))
            if review_data["status"] == "pass":
                break
            prompt = review["supplement"] + "\n\n" + "\n".join("- " + s for s in review_data["missing"])
    raise ValueError("No approval node")


STRING = {"type": "string"}
TOOLS = [function("list_files"), function("read_file", path=STRING),
         function("write_file", path=STRING, content=STRING)]


def operate(files, call):
    name = call["function"]["name"]
    try:
        args = json.loads(call["function"]["arguments"])
        if name == "list_files":
            return {"files": sorted(files)}
        path = args["path"]
        if not isinstance(path, str) or not path:
            raise ValueError
        if name == "write_file" and isinstance(args["content"], str):
            files[path] = args["content"]
            return {"path": path, "bytes": len(files[path].encode())}
        if name == "read_file":
            return {"content": files[path]} if path in files else {"error": "missing file"}
    except (KeyError, ValueError, TypeError):
        pass
    return {"error": "invalid operation"}


def execute(history, approval, language, client, mode, tools, limit):
    files, rows, ids = {}, [], set()
    for _ in range(limit):
        header = (TEMPLATES / f"execution_{mode}.{language}.txt").read_text(encoding="utf8")
        prompt = approval + "\n\n" + header
        last = {"role": "user", "content": prompt}
        if not rows:
            history.append(last)
        try:
            response = client("teacher", history, TOOLS if tools else None)
        except Filtered:
            if mode != "five":
                raise
            mode = "verifier"
            history.append({"role": "user", "content": (approval + "\n\n" if not rows else "") +
                            (TEMPLATES / f"execution_verifier.{language}.txt").read_text(encoding="utf8")})
            if not rows:
                history.pop(-2)
            response = client("teacher", history, TOOLS if tools else None)
        history.append(response)
        calls = response.get("tool_calls", [])
        if calls and not tools:
            raise ValueError("Unexpected tool request")
        results, events = [], []
        for call in calls:
            ident = call["id"]
            if not ident or ident in ids:
                raise ValueError("Duplicate or missing tool identifier")
            ids.add(ident)
            events.append({"type": "call", "id": ident})
        for call in calls:
            result = operate(files, call)
            results.append(dict(tool_call_id=call["id"], content=result))
            events.append({"type": "result", "id": call["id"]})
            history.append(dict(role="tool", tool_call_id=call["id"],
                                content=json.dumps(result, ensure_ascii=False)))
        rows.append(dict(public=response["content"], mode=mode, tool_calls=calls,
                         tool_results=results, events=events))
        if not calls:
            return rows, files
    raise ValueError("Execution limit reached before delivery")


def capture(task, language, mode, tools, client, limit):
    planning, history, approval = plan(task, language, client)
    execution, files = execute(history, approval, language, client, mode, tools, limit)
    return dict(run_id=uuid.uuid4().hex, question=task, language=language,
                models=client.models, planning=planning, execution=execution, files=files,
                final_delivery=execution[-1]["public"])
