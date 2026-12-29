"""Capture, reconstruct and replay a single run."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from capture import capture
from client import Client, review_result, review_tools
from protocol import (VERSION, TOOL_FREE_VERSION, event_timeline, prompts,
                      process_round, read_json, round_trace)


def fingerprint(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def check_events(row):
    calls, results = row.get("tool_calls", []), row.get("tool_results", [])
    ids = [c["id"] for c in calls]
    if len(set(ids)) != len(ids) or any(not i for i in ids):
        raise ValueError("Duplicate or empty call identifier")
    returned = [r["tool_call_id"] for r in results]
    if sorted(ids) != sorted(returned):
        raise ValueError("Pair every call with a result, including interruptions")
    expected = ([{"type": "call", "id": i} for i in ids] +
                [{"type": "result", "id": i} for i in returned])
    if expected != row.get("events", []):
        raise ValueError("Events disagree with the call or result order")


def reconstruct(archive, client, receipts):
    language = archive["language"]
    if not archive["run_id"] or not archive["question"].strip():
        raise ValueError("A task and run identifier are required")
    if not archive["planning"] or archive["planning"][-1]["node"] != "7" or not archive["execution"]:
        raise ValueError("Expected a final plan and execution")
    version = VERSION if any(r.get("events") for r in archive["execution"]) else TOOL_FREE_VERSION
    turns = []
    archive_hash = fingerprint(archive)
    for phase, side in (("planning", "p"), ("execution", "e")):
        for index, row in enumerate(archive[phase], 1):
            check_events(row)
            events = row.get("events", [])
            if phase == "planning" and events:
                raise ValueError("Unexpected planning tool interaction")
            material = [row.get("summary", ""), row["public"], round_trace(row)]
            source = "\n\n".join(s for s in material if s)
            if not source.strip():
                raise ValueError("Missing turn evidence")

            def invoke(role, dialogue):
                system = prompts(version, language)[role][0]
                messages = [{"role": "system", "content": system}]
                messages.extend({"role": "assistant" if who == role else "user", "content": text}
                                for who, text in dialogue)
                cleaner = role.startswith("cleaner")
                tools = review_tools(len(events)) if cleaner else None
                binding = fingerprint([archive_hash, phase, index, role, messages, tools])
                reply = client(role, messages, tools)
                receipts.append(dict(role=role, request_hash=binding, reply=reply))
                if cleaner:
                    return review_result(reply, len(events))
                if not reply["content"].strip() or reply.get("tool_calls"):
                    raise ValueError("Decoder must return prose")
                return {"text": reply["content"]}

            result = process_round(source, side, invoke, version=version, language=language,
                                   delivery=phase == "execution" and index == len(archive[phase]))
            if result["cleaner"]["decision"] != "approve":
                raise ValueError(f"{phase} turn {index} still needs revision after three drafts")
            text = result["text"]
            timeline = event_timeline(text, events, result["cleaner"].get("event_anchors"))
            turns.append(dict(phase=phase, turn=index, text=text, timeline=timeline,
                              events=events, drafts=result["exchanges"]))
    planning = "\n\n".join(t["text"] for t in turns if t["phase"] == "planning")
    full = "\n\n".join(t["text"] for t in turns)
    return dict(run_id=archive["run_id"], archive_hash=archive_hash,
                protocol=version, question=archive["question"], turns=turns,
                planning_cot=planning, full_cot=full, answer=archive["final_delivery"])


def replay(archive, saved):
    pending = iter(saved)
    actual = []

    def playback(role, messages, tools):
        item = next(pending, None)
        if not item or item["role"] != role:
            raise ValueError("Missing or misplaced replay response")
        return item["reply"]

    result = reconstruct(archive, playback, actual)
    if saved != actual:
        raise ValueError("Replay requests differ from the saved record")
    return result


def write(path, value):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(value, f, indent=2, ensure_ascii=False)
        f.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--task", type=Path, help="UTF-8 task file for live collection")
    modes.add_argument("--archive", type=Path, help="Reconstruct a saved run with live models")
    modes.add_argument("--replay", type=Path, help="Replay a directory of saved responses offline")
    parser.add_argument("--language", choices=["en", "zh"], default="en")
    parser.add_argument("--mode", choices=["five", "verifier"], default="five")
    parser.add_argument("--files", action="store_true", help="Allow in-memory file tools")
    parser.add_argument("--max-turns", type=int, default=20)
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    if args.replay:
        archive = read_json(args.replay / "archive.json")
        receipts = read_json(args.replay / "receipts.json")
        result = replay(archive, receipts)
    else:
        client = Client()
        if args.task:
            archive = capture(args.task.read_text(encoding="utf-8-sig"), args.language,
                              args.mode, args.files, client, args.max_turns)
        else:
            archive = read_json(args.archive)
        write(args.out / "archive.json", archive)
        receipts = []
        try:
            result = reconstruct(archive, client, receipts)
        finally:
            write(args.out / "receipts.json", receipts)
    write(args.out / "trace.json", result)
    print(f"{result['protocol']} | {len(result['turns'])} turns | {args.out / 'trace.json'}")


if __name__ == "__main__":
    main()
