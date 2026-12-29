"""Chat Completions transport. Request and response headers stay out of archives."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request


class Filtered(RuntimeError):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Client:
    def __init__(self):
        self.endpoint = os.environ["RECAST_ENDPOINT"]
        parsed = urllib.parse.urlsplit(self.endpoint)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
            raise ValueError("Provide the full HTTPS chat completions endpoint without credentials or query")
        self.token = os.environ["RECAST_TOKEN"]
        self.models = {role: os.environ["RECAST_" + role.upper()]
                       for role in ("teacher", "reviewer", "decoder", "cleaner")}
        self.transport = urllib.request.build_opener(NoRedirect)

    def __call__(self, role, messages, tools=None):
        model = self.models[role.split("-")[0]]
        payload = dict(messages=messages, model=model, stream=False)
        if tools:
            payload.update(tools=tools, tool_choice="required" if role.startswith("cleaner") else "auto")
        req = urllib.request.Request(self.endpoint, json.dumps(payload).encode(), headers={
            "Content-Type": "application/json", "Authorization": "Bearer " + self.token})
        try:
            with self.transport.open(req, timeout=300) as response:
                packet = json.load(response)
        except urllib.error.HTTPError as exc:
            try:
                code = json.loads(exc.read()).get("error", {}).get("code")
            except (ValueError, AttributeError):
                code = None
            if code == "content_filter":
                raise Filtered(role) from None
            raise RuntimeError(f"{role} request failed (HTTP {exc.code})") from None
        except (OSError, ValueError):
            raise RuntimeError(f"{role} transport or response error") from None
        choice = packet["choices"][0]
        if choice["finish_reason"] == "content_filter":
            raise Filtered(role)
        if choice["finish_reason"] not in ("stop", "tool_calls") or choice["message"].get("refusal"):
            raise ValueError(f"Incomplete {role} response")
        message = choice["message"]
        result = dict(role="assistant", content=message.get("content") or "")
        if message.get("tool_calls"):
            result["tool_calls"] = message["tool_calls"]
        if not result["content"].strip() and "tool_calls" not in result:
            raise ValueError(f"Empty {role} response")
        return result


def function(name, **properties):
    return {"type": "function", "function": {"name": name, "parameters": {
        "type": "object", "properties": properties, "required": list(properties),
        "additionalProperties": False}}}


def review_tools(count):
    opinion = {"type": "string"}
    approve = {"opinion": opinion}
    if count:
        approve["event_anchors"] = {
            "type": "array", "items": {"type": "string"}, "minItems": count, "maxItems": count,
            "description": "For each native event in order quote a unique exact substring starting at "
            "the first character of recast text after that event. Use the same quote for consecutive "
            "events at the same boundary, or an empty string at the end. Put results before their interpretation."}
    return [function("approve", **approve), function("revise", opinion=opinion)]


def review_result(reply, count):
    action, = reply["tool_calls"]
    name = action["function"]["name"]
    args = json.loads(action["function"]["arguments"])
    opinion = args["opinion"]
    if name not in ("approve", "revise") or not isinstance(opinion, str):
        raise ValueError("Invalid review")
    text = "\n".join(s for s in (reply.get("content"), opinion) if s)
    if name == "revise" and not text.strip():
        raise ValueError("No revision rationale")
    result = {"decision": name, "text": text}
    if count and name == "approve":
        anchors = args["event_anchors"]
        if not isinstance(anchors, list) or len(anchors) != count or not all(isinstance(a, str) for a in anchors):
            raise ValueError("Expected one anchor per event")
        result["event_anchors"] = anchors
    return result
