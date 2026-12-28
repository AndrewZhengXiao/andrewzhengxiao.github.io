"""Keep the lead example, its limits and the action plan readable without JS."""
import json
from pathlib import Path
import unittest

import board
import brief


def report():
    return json.loads((Path(__file__).parent / 'review-05.json').read_text(encoding='utf-8'))


class BriefTests(unittest.TestCase):
    def test_unassisted_reader(self):
        page = brief.render(report())
        anchors = ["付费意愿未知", "帮网店找出调价后", "虚构示例", "£90", "£100", "£10",
                   "谁核对了第一张订单", "为什么先查这件事", "怎么验证有人愿意买", "四个方向"]
        positions = [page.index(term) for term in anchors]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(page.count('class="idea"'), 4)
        self.assertEqual(page.count('class="citations"'), 4)
        self.assertIn("没有提到上面的旧价错单", page)
        self.assertIn("我们花钱请人核过", page)
        self.assertNotIn("{{", page)
        self.assertNotIn("<script", page)
        self.assertNotIn("logStatus", page)

    def test_sanitised_sources(self):
        data = report()
        bad = '<script>test()</script>'
        c = data["cards"][0]
        c["plain"]["topic"] = c["reviews"][0]["objection"] = bad
        c["evidence"][0].update(title=bad, url="javascript:test()")
        text = brief.render(data)
        self.assertNotIn(bad, text)
        self.assertNotIn("javascript:", text)
        self.assertIn("&lt;script&gt;", text)

    def test_compatible_with_archive_and_content_policy(self):
        old = json.loads((Path(__file__).parent / "initial.json").read_text(encoding='utf-8'))
        page = board.render([report(), old])
        self.assertIn('class="run editorial"', page)
        self.assertIn('class="workspace"', page)
        self.assertEqual(page.count('id="check"'), 1)
        self.assertEqual(page.count('<script>'), 1)
        for tag in ("script", "style"):
            content = page.split(f"<{tag}>")[1].split(f"</{tag}>")[0]
            self.assertIn("sha256-" + board._digest(content), page)
