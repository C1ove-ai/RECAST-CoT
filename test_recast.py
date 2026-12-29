import json
from pathlib import Path
import unittest

from capture import capture, execute, plan
from client import Filtered, review_tools
from protocol import (VERSION, TOOL_FREE_VERSION, event_timeline, load_templates,
                      process_round, prompts, read_json, validate_review)
from recast import check_events, reconstruct, replay


EXAMPLE = Path(__file__).resolve().parent / "examples" / "sum"


def response(text):
    return dict(role="assistant", content=text)


def decision(name="approve", opinion=""):
    return dict(role="assistant", content="", tool_calls=[
        {"function": {"name": name, "arguments": json.dumps({"opinion": opinion})}}])


class ProtocolTests(unittest.TestCase):
    def test_tool_free_pipeline(self):
        class Backend:
            models = dict.fromkeys(("teacher", "reviewer", "decoder", "cleaner"), "fixture")

            def __call__(self, role, messages, tools=None):
                if role == "reviewer":
                    return response('{"status":"pass","missing":[]}')
                if role.startswith("cleaner"):
                    return decision()
                return response("42")

        for language in ("en", "zh"):
            client = Backend()
            archive = capture("19 + 23", language, "verifier", False, client, 1)
            receipts = []
            trace = reconstruct(archive, client, receipts)
            self.assertEqual(trace["protocol"], TOOL_FREE_VERSION)
            self.assertEqual(len(trace["turns"]), 18)
            self.assertEqual(len(receipts), 36)
            self.assertEqual(trace, replay(archive, receipts))

    def test_languages(self):
        for language in ("en", "zh"):
            dialogue, review = load_templates(language, "sample")
            self.assertIn("sample", dialogue["turns"]["0"])
            self.assertEqual(len(dialogue["turns"]), 18)
            for version in (VERSION, TOOL_FREE_VERSION):
                self.assertEqual(set(prompts(version, language)),
                                 {"decoder-p", "decoder-e", "cleaner-p", "cleaner-e"})

    def test_follow_up_bound(self):
        def client(role, messages):
            if role == "teacher":
                return response("One reply")
            payload = json.loads(messages[-1]["content"])
            return response(json.dumps({"status": "retry", "missing": [payload["fixed_prompt"][:2]]}))

        for lang in ("en", "zh"):
            rows, _, _ = plan("sample", lang, client)
            self.assertEqual(len(rows), 34)
            self.assertEqual(rows[-1]["attempt"], 2)
            self.assertEqual(rows[-1]["review"]["status"], "retry")
        with self.assertRaises(ValueError):
            validate_review({"status": "retry", "missing": ["invented"]}, "fixed")

    def test_filter_fallback_and_files(self):
        replies = iter([Filtered(), dict(role="assistant", content="writing", tool_calls=[
            dict(id="a", function=dict(name="write_file", arguments='{"path":"a","content":"42"}'))]),
            response("The write succeeded.")])

        def send(role, messages, tools):
            res = next(replies)
            if isinstance(res, Exception):
                raise res
            return res

        rows, files = execute([], "start", "zh", send, "five", True, 3)
        self.assertEqual(files, {"a": "42"})
        self.assertEqual(rows[0]["mode"], "verifier")
        check_events(rows[0])
        rows[0]["tool_results"].clear()
        with self.assertRaises(ValueError):
            check_events(rows[0])

    def test_review_limit(self):
        def reject(role, messages, tools):
            if role.startswith("cleaner"):
                return decision("revise", "Check the evidence.")
            return response("draft")

        receipts = []
        with self.assertRaisesRegex(ValueError, "three drafts"):
            reconstruct(read_json(EXAMPLE / "archive.json"), reject, receipts)
        self.assertEqual(len(receipts), 6)

    def test_revision(self):
        for lang in ("en", "zh"):
            for side in ("p", "e"):
                replies = iter([dict(text="a"), dict(decision="revise", text="fix"),
                                dict(text="b"), dict(decision="approve", text="")])
                result = process_round("record", side, lambda *args: next(replies),
                                       delivery=side == "e", language=lang)
                self.assertEqual(result["exchanges"], 2)
                self.assertEqual(result["text"], "b")

    def test_alignment(self):
        self.assertEqual(event_timeline("first then", [1, 2], ["then", "missing"]),
                         [{"text": "first "}, {"event": 0}, {"text": "then"}, {"event": 1}])
        spec = review_tools(2)[0]["function"]["parameters"]["properties"]
        self.assertEqual(spec["event_anchors"]["minItems"], 2)

    def test_offline(self):
        archive = read_json(EXAMPLE / "archive.json")
        saved = read_json(EXAMPLE / "receipts.json")
        trace = replay(archive, saved)
        self.assertEqual(trace["answer"], "42")
        self.assertEqual(trace["turns"][0]["drafts"], 2)
        self.assertEqual(trace["turns"][-2]["timeline"][-1], {"event": 1})
        archive["execution"][0]["public"] += "changed"
        with self.assertRaisesRegex(ValueError, "differ"):
            replay(archive, saved)


if __name__ == "__main__":
    unittest.main()
