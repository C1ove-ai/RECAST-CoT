"""Planning coverage, four-role review and alignment to recorded events."""
import json
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parent / "prompts"
ZH_DELIVERY = {
    "decoder-e": "这是最终交付轮。明确写出交付决定，并保留仍未验证的事项。",
    "cleaner-e": "这是最终交付轮。检查改写稿是否明确写出了交付决定。",
}
ZH_REPAIR = "请根据上述意见和原文修订以下稿件，仅返回修订后的完整正文。"


def read_json(path):
    return json.loads(path.read_bytes())


def prompts(version, language="en"):
    if language not in ("en", "zh") or version not in (VERSION, TOOL_FREE_VERSION):
        raise ValueError("Unknown reconstruction protocol")
    family = "math" if version == TOOL_FREE_VERSION else "tools"
    return read_json(TEMPLATES / f"{family}.{language}.json")


def load_templates(language, question):
    if language not in {"zh", "en"} or not question.strip():
        raise ValueError("Supply a nonempty task and choose zh or en")
    dialogue = read_json(TEMPLATES / f"planning_cot.{language}.json")
    review = read_json(TEMPLATES / f"turn_review.{language}.json")
    turns = dialogue["turns"]
    if list(turns)[:1] != ["0"] or list(turns)[-2:] != ["7", "8"] or turns["0"].count("{task}") != 1:
        raise ValueError("Invalid opening, final plan or approval nodes")
    return {**dialogue, "question": question,
            "turns": {**turns, "0": turns["0"].replace("{task}", question, 1)}}, review


def validate_review(decision, fixed_prompt):
    if decision == {"status": "pass", "missing": []}:
        return decision
    if isinstance(decision, dict) and set(decision) == {"status", "missing"} and decision["status"] == "retry":
        missing = decision["missing"]
        if (isinstance(missing, list) and missing
                and all(isinstance(item, str) and item.strip() and item in fixed_prompt for item in missing)):
            return {**decision, "missing": list(dict.fromkeys(missing))}
    raise ValueError("Review must pass or identify omissions quoted from the fixed prompt")


VERSION = "four-role-v6"


TOOL_FREE_VERSION = "four-role-toolfree-v2"


DELIVERY = {
    "decoder-e": 'This is the final delivery round, so the Proceed decision should be changed from "I will continue checking..." to "I have decided to deliver...."',
    "cleaner-e": "This round is the final delivery round, and the recast text should explicitly state the decision to make the final delivery.",
}


REPAIR = "请严格遵守你的系统提示词给你指定的任务以及输出规范，现在开始处理以下文本吧："


def process_round(native, side, invoke, *, delivery=False, version=VERSION, language="en"):
    decoder, cleaner = "decoder-" + side, "cleaner-" + side
    spec = prompts(version, language)
    delivery_notes, repair = (DELIVERY, REPAIR) if language == "en" else (ZH_DELIVERY, ZH_REPAIR)
    instruction = spec[decoder][1].replace("<逐轮原文>", native)
    dialogue = []
    for attempt in range(1, 4):
        dialogue.append(("request", (delivery_notes[decoder] + "\n" if delivery else "") + instruction))
        draft = invoke(decoder, dialogue)["text"]
        dialogue.append((decoder, draft))
        prefix, suffix = spec[cleaner][1].split("<decoder逐轮完整文本>")
        dialogue.append(("request", (delivery_notes[cleaner] + "\n" if delivery else "") + prefix + draft + suffix.replace("<教师逐轮完整原文>", native)))
        review = invoke(cleaner, dialogue)
        if review["decision"] not in ("approve", "revise"):
            raise ValueError("Unknown Cleaner decision")
        dialogue.append((cleaner, review["text"]))
        if review["decision"] == "approve":
            break
        instruction = review["text"] + repair + draft
    return dict(text=draft, exchanges=attempt, cleaner=review, dialogue=dialogue)


def round_trace(row):
    if not row.get("events"):
        return ""
    trajectory = {"calls": row["tool_calls"],
                  "results": [{k: v for k, v in result.items() if k != "observation"}
                              for result in row["tool_results"]],
                  "events": row["events"]}
    return json.dumps(trajectory, ensure_ascii=False)


def event_timeline(text, events, anchors):
    """Each anchor quotes the first characters AFTER its event, or "" at the end."""
    positions = []
    for index in range(len(events)):
        quote = anchors[index] if isinstance(anchors, list) and index < len(anchors) else None
        offset = text.find(quote) if isinstance(quote, str) and quote else -1
        if offset < 0 or text.find(quote, offset + 1) != -1:
            offset = len(text)
        positions.append((offset, index))
    timeline = []
    pos = 0
    for end, index in sorted(positions):
        if end > pos:
            timeline.append({"text": text[pos:end]})
        timeline.append({"event": index})
        pos = end
    if pos < len(text):
        timeline.append({"text": text[pos:]})
    return timeline
