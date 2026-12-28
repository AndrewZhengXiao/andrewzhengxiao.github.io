"""Render the editorial guide, keeping source text escaped and shared between editions."""
from pathlib import Path
from html import escape
import re

from sources import safe_url

ROOT = Path(__file__).resolve().parent
TEMPLATE = (ROOT / "brief.html").read_text(encoding="utf-8")
CSS = (ROOT / "brief.css").read_text(encoding="utf-8")
JS = (ROOT / "brief.js").read_text(encoding="utf-8")
STATUS = {"试访":"先问", "待查":"备选", "搁置":"暂停"}


def link(url, text):
    if not safe_url(url):
        return escape(text)
    return (f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">'
            f'{escape(text)} <span aria-hidden="true">↗</span></a>')


def evidence(record):
    title = link(record["url"], record["title"])
    return (f'<li><strong>{title}</strong><small>{escape(record["kind"])}</small>'
            f'<q lang="en">{escape(record["quote"])}</q></li>')


def row(card):
    blurb = card["plain"]
    topic, buyer, why, needed = [escape(blurb[k]) for k in ("topic", "payer", "why", "needed")]
    status = escape(card["status"])
    decision = escape(STATUS.get(card["status"], card["status"]))
    body = "".join(f'<p><b>{key}</b>{escape(card[field])}</p>'
                   for key, field in (("遇到的麻烦","pain"),("具体怎么试","experiment"),
                                      ("客户能自己做吗","ai_risk"),("什么时候停","stop")))
    views = "".join(f'<p><b>{escape(v["by"])}</b>{escape(v["objection"])} '
                    f'{escape(v["check"])}</p>' for v in card["reviews"])
    cites = "".join(evidence(item) for item in card["evidence"])
    return f"""<details class="idea" data-status="{status}">
      <summary>
        <span class="br-topic"><strong>{topic}</strong><em>{decision}</em></span>
        <span><small>潜在买方</small>{buyer}</span>
        <span><small>判断依据</small>{why}</span>
        <span><small>还缺什么</small>{needed}</span>
      </summary>
      <div class="idea-more">
        <div class="br-detail"><h3>{escape(card["title"])}</h3>{body}</div>
        <div class="br-review"><h3>圆桌质疑</h3>{views}
          <p><b>结论</b>{escape(card["response"])}</p></div>
        <div class="citations"><h3>原始资料与反证</h3><ul>{cites}</ul></div>
      </div>
    </details>"""


def render(data):
    cards = data['cards']
    refs = {e["id"]: e["url"] for c in cards for e in c["evidence"]}
    values = {key: link(refs[key], title) for key, title in (
        ("S1", "商户评价原文"), ("S2", "平台自测指南"),
        ("S3", "草稿测试指南"), ("S5", "服务商目录"), ("E1", "储能合作公告"))}
    values.update(
        directory=link(refs["S5"], "去伙伴目录找人"),
        source=escape(data["source_mode"]),
        queries=escape("、".join(data["queries"])),
        date=escape(data["date"]),
        rows="".join(row(c) for c in cards),
        filters="".join(f'<button data-status="{s}" aria-pressed="{str(not s).lower()}">'
                        f'{label} <span>{sum(not s or s==c["status"] for c in cards)}</span></button>'
                        for s, label in (("", "全部"), *STATUS.items())))
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values[m[1]], TEMPLATE)
