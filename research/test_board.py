import html
import unittest

from board import inject, render


def sample():
    item = dict(id="S1", title="Energy measurement", url="https://example.com/?item=1&lang=en",
                origin="摘录", published="2026-01-03", quote="How to measure energy",
                kind="客户反馈", stance="支持")
    card = dict(id="p1", title="固件升级后的耗电排查", buyer="电池传感器的固件负责人",
                pain="升级后休眠耗电升高，开发团队不能稳定复现。", author="claude",
                status="试访", reason="找一位有明确发版日期的工程经理，先确认谁批准外包费。",
                challenge="团队已有测量工具，为什么还要委托别人？",
                ai_risk="仪器厂商可以内置自动分析，收费空间会缩小。",
                experiment="联系三位固件负责人，询问最近一次排查的工时和费用。",
                stop="决策人都能用自有工具完成，停止对外报价。",
                change="不再优先考虑销售专用测试硬件。", response="只处理难复现问题。",
                reviews=[dict(by="gpt", objection="自测可能足够。", check="查仪表手册。", vote="待查")],
                evidence=[item])
    return dict(id="sample", date="2026-01-05", models=dict(gpt="a", claude="b", gemini="c"),
                source_mode="演示", queries=["energy"], chair="gemini",
                summary="先确认固件发版前的功耗异常是否值得付费排查。两家维修店愿意开放收件流程时，再考虑珠宝旧损记录。",
                cards=[card, dict(card, title="戒指维修收件与旧损记录", status="待查", buyer="珠宝维修店长"),
                       dict(card, title="评级币批量采集和上架", status="搁置", buyer="专业币商")])


class BoardTests(unittest.TestCase):
    def test_transcript(self):
        data = sample()
        older = dict(data, date="2025-10-11", cards=[])
        page = render([data, older], demo=True)
        self.assertIn("示例数据 · 未调用三家 API", page)
        self.assertLess(page.index(data["date"]), page.index(older["date"]))
        for text in ("试访", "搁置", "待查", "只处理难复现问题。", "查仪表手册。", "Energy measurement",
                     "How to measure energy", 'href="https://example.com/?item=1&amp;lang=en"',
                     'rel="noopener noreferrer"', "本期没有候选需求。"):
            self.assertIn(text, page)
        self.assertNotIn("示例数据", render([data]))
        self.assertIn("暂无已完成", render([]))

    def test_editorial_review_and_previous_issue(self):
        data = sample()
        data.update(id="review-05", chair="研究复审", models={"采购": "核对预算"})
        for card in data["cards"]:
            card["author"] = "产品"
            card["reviews"][0]["by"] = "采购"
        data["cards"].append(dict(data["cards"][-1], title="额外搁置方向"))
        page = render([data])
        for text in ("找付款方", "查能否拆购", "对照自建", "搁置<span>2</span>",
                     'aria-controls="report-1-4"', 'id="report-1-4"', "额外搁置方向"):
            self.assertIn(text, page)
        for name in ("GPT", "Claude", "Gemini"):
            self.assertNotIn(name, page)
        archive = render([data, sample()])
        self.assertIn('id="report-2-4"', archive)
        self.assertIn('id="report-1-3"', archive)
        self.assertIn("Gemini 主持", archive)
        self.assertNotIn("<article hidden", archive)

    def test_html_and_links(self):
        data = sample()
        payload = '"><script>evil()</script>'
        data["models"]["gpt"] = data["summary"] = payload
        card = data["cards"][0]
        card["title"] = card["response"] = card["status"] = payload
        card["reviews"][0]["objection"] = payload
        item = card["evidence"][0]
        item["quote"] = item["title"] = payload
        for url in ["javascript:alert(1)", "data:,x", "//evil.org", 'https://localhost/',
                    'https://evil.com/" onmouseover="evil()', 'https://[badh']:
            item["url"] = url
            page = render([data])
            self.assertIn(html.escape(payload), page)
            self.assertNotIn(payload, page)
            self.assertNotIn("<a href=", page)
            self.assertEqual(1, page.count("<script>"))
            self.assertIn("default-src 'none'", page)

    def test_injection(self):
        left = '<body>保留\r\n<!-- VENTURE:START -->'
        right = '<!-- VENTURE:END -->\r\n保留</body>'
        page = render([sample()])
        result = inject(left + "移除" + right, page)
        self.assertTrue(result.startswith(left) and result.endswith(right))
        self.assertNotIn("移除", result)
        self.assertIn(html.escape(page), result)
        self.assertEqual(result, inject(result, page))
        self.assertNotIn("allow-same-origin", result)
        self.assertIn('sandbox="allow-scripts ', result)
        for broken in (right, left, right + left, left + left + right, left + right + right,
                       "<script>" + left + right + "</script>"):
            with self.assertRaises(ValueError):
                inject(broken, page)
