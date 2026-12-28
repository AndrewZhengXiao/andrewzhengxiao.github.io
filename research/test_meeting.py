import json
from pathlib import Path
from unittest import TestCase, mock
from tempfile import TemporaryDirectory
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from datetime import UTC, datetime
import meeting
import run

HERE = Path(__file__).parent
CFG = run.read(HERE / 'config.json')
DAY = "2026-12-28"


def search(q, recent, limit):
    host = "forum.org" if recent else "competitor.com"
    return [{"title": "First-person evidence" if recent else "Competitor",
             "text": ("Our shop still enters all invoices manually." if recent else
                      "This is automated in the existing software."),
             "url": "https://" + host + "/" + q.replace(" ", "-"), "published": DAY,
             "origin": "Tavily extract"}]


def ref(row, yes):
    return {"id": row["id"], "kind": "用户自述" if yes else "替代方案", "quote": row["text"],
            "stance": "支持" if yes else "反证"}


class Replay:
    def __init__(self):
        self.log = []

    def __call__(self, name, system, prompt, max_tokens):
        data = json.loads(prompt.split("\n", 1)[1])
        self.log.append((name, data))
        if "sources" in data:
            return {"title": "candidate " + name, "buyer": "B", "pain": "P",
                    "counter_query": name + " free alternative",
                    "evidence": [ref(data["sources"][0], True)]}
        if "peers" in data:
            return {"reviews": [{"id": p["id"], "vote": "待查", "objection": "O",
                                 "check": "check", "evidence": [ref(p["sources"][-1], False)]}
                                for p in data["peers"]]}
        if "proposal" in data:
            return {"response": "R"}
        return {"summary": "S", "cards": [
            {"id": p["id"], "status": "试访", "reason": "r", "challenge": "c",
             "ai_risk": "a", "experiment": "e", "stop": "s", "change": "n"} for p in data["proposals"]]}


def simulate(ask, fn=search, prior=None, index=0):
    batches = meeting.collect(CFG, 0, True, fn)
    return meeting.deliberate(CFG, prior or [], ["匿名反馈"], DAY, True, batches,
                              ask=ask, search=fn, index=index)


class TestRoundtable(TestCase):
    def test_ten_calls_and_blind_round(self):
        bot = Replay()
        report = simulate(bot)
        self.assertEqual(len(bot.log), 10)
        self.assertEqual(Counter(name for name, _ in bot.log), {"gpt": 4, "gemini": 3, "claude": 3})
        self.assertEqual([c["status"] for c in report["cards"]], ["试访", "试访", "待查"])
        for name, data in bot.log:
            if "sources" in data:
                self.assertFalse(set(data) & {"history", "feedback", "peers"})
            if "peers" in data:
                self.assertTrue(all(p["author"] != name for p in data["peers"]))
                self.assertEqual(len(data["peers"]), 2)
            if "proposal" in data:
                self.assertEqual(len(data["proposal"]["reviews"]), 2)
        for c in report["cards"]:
            self.assertEqual(len(c["evidence"]), 2)
            self.assertEqual({r["by"] for r in c["reviews"]}, set(meeting.NAMES) - {c["author"]})
        self.assertNotIn("匿名反馈", json.dumps(report, ensure_ascii=False))

    def test_rotation_and_staleness(self):
        prev = simulate(Replay())
        later = simulate(Replay(), prior=[prev], index=1)
        self.assertNotEqual(prev["chair"], later["chair"])
        self.assertNotEqual(prev["cards"][0]["author"], later["cards"][0]["author"])
        self.assertTrue(all(c['status'] == '待查' for c in later['cards']))
        self.assertEqual([meeting.slot(d) for d in (DAY, '2026-12-31', '2027-01-04')], [0, 1, 2])

    def test_invalid_quote_and_counter_url_stop(self):
        for bad in ["quote", "unsafe"]:
            bot = Replay()
            def broken(*args, **kwargs):
                answer = bot(*args, **kwargs)
                if "counter_query" in answer:
                    if bad == "quote":
                        answer["evidence"][0]["quote"] = "This text was invented by the model."
                    else:
                        answer["counter_query"] = "https://bad.example"
                return answer
            with self.assertRaises(meeting.Rejected):
                simulate(broken)
            self.assertEqual(len(bot.log), 3)

    def test_insufficient_or_single_host_evidence(self):
        for why in ("snippet", "single"):
            def weak(q, recent, limit):
                row = search(q, recent, limit)[0]
                if why == "snippet":
                    row["origin"] = "Tavily snippet"
                else:
                    row["url"] = row["url"].replace("competitor.com", "www.forum.org")
                return [row]
            report = simulate(Replay(), fn=weak)
            self.assertTrue(all(c['status'] == '待查' for c in report['cards']))

    def test_empty_round_and_missing_participant(self):
        with self.assertRaises(meeting.Rejected):
            simulate(lambda *a, **k: {"abstain": "没有发现"})
        def broken(*args, **kwargs):
            if args[0] == "claude":
                raise RuntimeError("API failure")
            return Replay()(*args, **kwargs)
        with self.assertRaises(RuntimeError):
            simulate(broken)

    def test_partial_abstention(self):
        bot = Replay()
        def except_one(*args, **kwargs):
            if args[0] == "gemini" and "第一轮" in args[1]:
                return {"abstain": "weak signal"}
            return bot(*args, **kwargs)
        report = simulate(except_one)
        self.assertEqual(len(report["cards"]), 2)
        self.assertEqual(report["abstained"]["gemini"], "weak signal")
        self.assertTrue(all(len(c["reviews"]) == 2 for c in report["cards"]))

    def test_same_day_no_rebill_template_and_failure(self):
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            root = Path(tmp)
            for name in ["config.json", "sample.json", "feedback.json"]:
                (root / name).write_bytes((HERE / name).read_bytes())
            (root / "template.html").write_text("START<!-- VENTURE:START -->old<!-- VENTURE:END -->END")
            run.run("demo", root)
            self.assertFalse((root / "site/index.html").exists())
            dest = root / "site/index.html"
            run.save(dest, "last-good")
            with mock.patch("providers.preflight"), mock.patch("sources.search", side_effect=search):
                with mock.patch("meeting.deliberate", side_effect=meeting.Rejected("bad citation")):
                    with self.assertRaises(meeting.Rejected):
                        run.run("live", root)
                self.assertEqual(dest.read_text(), "last-good")
                report = simulate(Replay())
                report["id"] = report["date"] = datetime.now(UTC).date().isoformat()
                with mock.patch("meeting.deliberate", return_value=report) as call:
                    run.run("live", root)
                    self.assertTrue(dest.read_text().startswith("START<!--"))
                    self.assertTrue(dest.read_text().endswith("-->END"))
                    self.assertNotIn("示例数据", dest.read_text())
                    previous = dest.read_bytes()
                    run.run("live", root)
                    call.assert_called_once()
                    self.assertEqual(previous, dest.read_bytes())
