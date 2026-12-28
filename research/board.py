"""Self-contained Chinese review archive. The model never writes HTML or JavaScript."""
from __future__ import annotations

import base64
import hashlib
from html import escape
from html.parser import HTMLParser

from sources import safe_url

_NAMES = {"claude": "Claude", "gpt": "GPT", "gemini": "Gemini"}
_COLORS = {"试访": "green", "待查": "yellow", "搁置": "grey",
           "支持": "green", "反证": "pink", "背景": "grey"}


def _e(value: object) -> str:
    return escape(str(value), quote=True)


def _name(key: str) -> str:
    return _e(_NAMES.get(key, key))


def _badge(label: str) -> str:
    return f'<span class="badge {_COLORS.get(label, "grey")}">{_e(label)}</span>'


def _link(url: str, title: str) -> str:
    """Only emit clickable HTTPS links. Upstream retrieval also validates sources."""
    if not safe_url(url):
        return _e(title)
    return (f'<a href="{_e(url)}" target="_blank" rel="noopener noreferrer">'
            f'{_e(title)} <span aria-hidden="true">↗</span></a>')


def _review(item: dict) -> str:
    cite = (" · 引文 " + " / ".join(item["cites"])) if item.get("cites") else ""
    return f"""<div class="review">
      <div class="review-top"><b>{_name(item['by'])}</b>{_badge(item['vote'])}</div>
      <p>{_e(item['objection'])}</p>
      <p class="note"><b>核查</b>　{_e(item['check'])}{_e(cite)}</p>
    </div>"""


def _evidence(item: dict) -> str:
    return f"""<div class="source">
      <div class="meta">{_badge(item['stance'])}<span>{_e(item['kind'])}</span>
        <span>{_e(item['id'])}</span></div>
      <strong>{_link(item['url'], item['title'])}</strong>
      <blockquote>{_e(item['quote'])}</blockquote>
      <p class="note">{_e(item['origin'])}　{_e(item['published'])}</p>
    </div>"""


def _card(item: dict, n: int) -> str:
    reviews = "".join(_review(r) for r in item["reviews"]) or "<p>未提供复审意见</p>"
    sources = "".join(_evidence(s) for s in item["evidence"]) or "<p>暂无可展示的来源</p>"
    response = ""
    if item.get("response"):
        response = (f'<div class="review"><h3>提案方复答 · {_name(item["author"])}</h3>'
                    f'<p>{_e(item["response"])}</p></div>')
    return f"""<article>
      <div class="meta"><span class="index">{n:02}</span>{_badge(item['status'])}
        <span>{_name(item['author'])} 提案</span></div>
      <h2>{_e(item['title'])}</h2>
      <p class="buyer">{_e(item['buyer'])}</p>
      <div class="judgment"><h3>本轮判断</h3><p>{_e(item['reason'])}</p></div>
      <dl>
        <dt>具体痛点</dt><dd>{_e(item['pain'])}</dd>
        <dt>关键质疑</dt><dd>{_e(item['challenge'])}</dd>
        <dt>AI 替代风险</dt><dd>{_e(item['ai_risk'])}</dd>
        <dt>判断变化</dt><dd>{_e(item['change'])}</dd>
      </dl>
      <div class="steps">
        <section><h3>下一步试验</h3><p>{_e(item['experiment'])}</p></section>
        <section><h3>停止条件</h3><p>{_e(item['stop'])}</p></section>
      </div>
      <details><summary>交叉质疑 <span>{len(item['reviews'])}</span></summary>{reviews}{response}</details>
      <details><summary>原文与反证 <span>{len(item['evidence'])}</span></summary>
        <p class="note">引文可回到来源核查。片段匹配不保证结论成立，报价、意向和团队实收须分开记录。</p>
        {sources}</details>
      <footer>候选编号　{_e(item['id'])}</footer>
    </article>"""


def _run(run: dict) -> str:
    cards = run["cards"]
    first = run.get("id") == "research-01"
    badge = "公开资料复审" if first else _name(run["chair"]) + " 主持"
    diagram = _ORBIT.replace(">GPT<", ">需求<").replace(">Claude<", ">经营<").replace(">Gemini<", ">技术<") if first else _ORBIT
    methods = "".join(f"<dt>{_name(k)}</dt><dd>{_e(v)}</dd>" for k, v in run["models"].items())
    passed = "".join(f"<dt>{_name(n)} 弃权</dt><dd>{_e(v)}</dd>" for n, v in run.get("abstained", {}).items())
    queries = "".join(f"<li>{_e(q)}</li>" for q in run["queries"])
    options = "".join(
        f'<button type="button" class="option" data-status="{_e(card["status"])}">'
        f'<span class="minirow"><span class="index">{n:02}</span>{_badge(card["status"])}</span>'
        f'<strong>{_e(card["title"])}</strong><span class="brief">{_e(card["buyer"])}</span>'
        f'</button>' for n, card in enumerate(cards, 1))
    filters = "".join(f'<button type="button" data-filter="{_e(s)}">{_e(s or "全部")}</button>'
                      for s in ("", "试访", "待查", "搁置"))
    articles = "".join(_card(c, i) for i, c in enumerate(cards, 1))
    empty = '<p class="empty">本期没有候选需求。</p>' if not cards else ""
    return f"""<section class="run">
      <div class="intro">
        <div class="lede">
          <div class="meta"><time>{_e(run["date"])}</time>
            <span class="divider"></span><span>{badge}</span>
            <span class="divider"></span><span>{len(cards)} 个候选</span></div>
          <h1>创业需求圆桌</h1><p>{_e(run["summary"])}</p>
        </div>
        {diagram}
      </div>
      <div class="workspace">
        <aside>
          <div class="controls">
            <div class="caption"><b>本期候选</b><output aria-live="polite"></output></div>
            <label class="search">
              <svg width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor"
                stroke-width="1.6" aria-hidden="true"><circle cx="8" cy="8" r="5.5"/>
                <path d="M12 12l5 5"/></svg>
              <input type="search" placeholder="搜索需求、买家或证据" aria-label="搜索本期报告">
            </label>
            <div class="filters" role="group" aria-label="按判断筛选">{filters}</div>
            <div class="choices">{options}</div>
          </div>
          <details class="method"><summary>评审与检索记录</summary>
            <dl>{methods}{passed}<dt>来源</dt><dd>{_e(run["source_mode"])}</dd>
            <dt>期号</dt><dd>{_e(run["id"])}</dd></dl>
            <b>检索词</b><ul>{queries}</ul>
          </details>
        </aside>
        <div class="content">{empty}{articles}
          <p class="empty" hidden>没有符合条件的候选。请清空关键词或选择「全部」。</p>
        </div>
      </div>
    </section>"""


# Three intersecting lenses. No remote fonts, tracking pixels or external scripts.
_ORBIT = """<svg class="orbit" viewBox="0 0 300 184" aria-hidden="true">
<g stroke-width="1.3" fill-opacity=".13">
<circle cx="150" cy="71" r="58" stroke="#387c6b" fill="#529e86"/>
<circle cx="114" cy="113" r="58" stroke="#b57840" fill="#e8ae72"/>
<circle cx="186" cy="113" r="58" stroke="#517a91" fill="#5b95b5"/>
</g>
<g text-anchor="middle" font-family="system-ui,sans-serif" font-size="12" font-weight="600">
<text x="150" y="44" fill="#286253">GPT</text>
<text x="92" y="128" fill="#814f21">Claude</text>
<text x="208" y="128" fill="#2e5d76">Gemini</text>
</g>
<circle cx="150" cy="96" r="8" fill="#215c50" stroke="#f5f7f2" stroke-width="3"/>
</svg>"""

_STYLE = """
:root{--ink:#172e2b;--muted:#566a65;--line:#d7e0da;--green:#12634e;--tint:#ecf5ef}
*{box-sizing:border-box}
body{margin:0;background:#f5f7f3;color:var(--ink);font:15px/1.65 system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
main,header{max-width:1152px;width:92%;margin:auto}
[hidden]{display:none!important}
button,input,select{font:inherit;color:inherit}
button,select,summary{cursor:pointer}
button{padding:0;background:none;border:0}
a{color:var(--green);text-decoration-thickness:1px;text-underline-offset:4px}
a:hover{text-decoration-thickness:2px}
:focus-visible{outline:3px solid #337cbb;outline-offset:3px}
h1,h2,h3,p,dl,dd,blockquote{margin:0}
h1,h2{line-height:1.32;letter-spacing:-.035em}
h1{font-size:clamp(32px,4.5vw,49px);margin:9px 0 13px}
h2{font-size:clamp(23px,2.5vw,31px);margin:13px 0 5px}
h3{font-size:14px;color:var(--green);margin-bottom:3px}
header,.brand,.period,.demo,.intro,.meta,.caption,.review-top,.minirow,.search,.filters{display:flex;align-items:center}
header{min-height:72px;justify-content:space-between;gap:12px;border-bottom:1px solid var(--line);padding:14px 0}
.brand{gap:11px;font-size:17px;letter-spacing:.03em;font-weight:750}
.brand span{font-size:10px;letter-spacing:.17em;color:var(--muted);font-weight:650}
.demo{font-size:13px;font-weight:650;line-height:1.6;background:#fbedcc;color:#714812;border-radius:6px;padding:6px 12px}
.period{gap:10px;color:var(--muted);font-size:13px}
select{font-weight:600;max-width:210px;border:1px solid var(--line);border-radius:7px;padding:7px 10px;background:#fff;color:var(--ink)}
.intro{justify-content:space-between;gap:3%;padding:30px 0}
.lede{max-width:780px}
.meta{gap:12px;color:var(--muted);font-size:13px;flex-wrap:wrap}
time,.index,.caption output{font-variant-numeric:tabular-nums}
time,.index{font-weight:700;color:var(--green)}
.divider{width:3px;height:3px;border-radius:50%;background:#95a9a0}
.lede p{line-height:1.8;color:#3f5751;font-size:16px}
.orbit{width:27%;flex-shrink:0;max-height:182px}
.workspace{display:grid;grid-template-columns:minmax(250px,29%) minmax(0,1fr);gap:28px;align-items:start;margin-bottom:60px}
.caption,.review-top{justify-content:space-between}
.caption{margin:2px 0 12px}
.caption b{font-size:17px}
.caption output,.brief,.note,footer,.buyer,.method{color:var(--muted);font-size:13px}
.search,.option,article,.empty{background:#fff;border:1px solid var(--line);border-radius:12px}
.search{gap:10px;padding:10px 14px;color:var(--muted);border-radius:8px}
.search:focus-within{border-color:var(--green);box-shadow:0 0 0 2px #12634e33}
.search input{background:none;border:none;outline:none;min-width:0;width:100%;font-size:14px;padding:0}
.search input::-moz-placeholder{color:#657771}
.search input::placeholder{color:#657771}
.filters{gap:5px;margin:12px 0 16px}
.filters button{flex:1;border-radius:7px;font-size:14px;padding:6px 0;color:var(--muted)}
.filters button:hover,.option:hover{background:#eef2ee}
.filters button[aria-pressed=true]{background:#214d43;color:white}
.choices{display:grid;gap:10px}
.option{text-align:left;display:block;width:100%;padding:16px 18px}
.option[aria-pressed=true]{border-color:#287b66;box-shadow:inset 3px 0 0 var(--green);background:#f0f8f2}
.minirow{gap:10px}
.index{white-space:nowrap;flex-shrink:0;letter-spacing:.07em;font-size:13px}
.option strong,.option .brief{display:block}
.option strong{margin:7px 0 2px;font-size:16px;line-height:1.45}
.option .brief{line-height:1.6}
.badge{padding:2px 9px;border-radius:5px;white-space:nowrap;font-size:12px;font-weight:700}
.green{background:#d9eee3;color:#0d6449}
.yellow{background:#f9ecd0;color:#83540e}
.grey{background:#e9edec;color:#50605d}
.pink{background:#fbe2de;color:#953e32}
article{padding:clamp(20px,3vw,36px);box-shadow:0 5px 14px #253d3106;margin-bottom:20px}
.buyer{font-size:15px}
.buyer:before{content:"买方　";font-size:13px;color:var(--green);font-weight:700}
.judgment{background:var(--tint);padding:15px 20px;border-radius:8px;margin:20px 0}
dl{display:grid;grid-template-columns:92px minmax(0,1fr);gap:14px 16px;margin:22px 0}
dt{font-weight:650;font-size:14px;color:var(--muted)}
.steps{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-bottom:24px}
.steps section{border-top:2px solid #96bbac;padding-top:12px}
.steps section+section{border-color:#d8ad81}
.steps section+section h3{color:#89511a}
details{border-top:1px solid var(--line)}
summary{list-style:none;font-weight:650;padding:15px 0;display:flex;align-items:center;gap:8px}
summary::-webkit-details-marker{display:none}
summary:after{content:"+";margin-left:auto;font:21px/1 system-ui;color:var(--green)}
details[open]>summary:after{content:"−"}
summary span{background:#edf1ee;font-size:12px;color:var(--muted);border-radius:6px;padding:1px 7px}
.method{margin-top:18px}
.method dl{margin:0 0 12px;grid-template-columns:60px minmax(0,1fr);gap:6px}
.method dt{font-size:13px}
.method ul{padding-left:20px;margin-top:5px}
.review,.source{padding:13px 0 19px}
.review+.review,.source+.source{border-top:1px dashed var(--line)}
.review-top,.source .meta{margin-bottom:8px}
.review .note{margin-top:6px}
.source{font-size:14px}
blockquote{margin:11px 0 7px;white-space:pre-wrap;border-left:3px solid var(--line);padding:3px 0 3px 15px;color:#384c46}
footer{border-top:1px solid var(--line);padding-top:14px;font-size:12px}
.empty{color:var(--muted);padding:35px 20px;text-align:center}
html:not(.active) .controls,html:not(.active) .period{display:none}
html:not(.active) .workspace{display:block}
@media(max-width:920px){
  .workspace{gap:16px;grid-template-columns:245px minmax(0,1fr)}
  .brand span{display:none}
  .steps{grid-template-columns:1fr}
  dl{gap:12px 14px}
}
@media(max-width:740px){
  header{min-height:58px;flex-wrap:wrap;gap:10px}
  .demo{order:3;width:100%;justify-content:center}
  .period{gap:6px}
  .period>span{display:none}
  .brand{font-size:15px;gap:7px}
  .brand svg{width:25px}
  .orbit,.caption,.option .brief{display:none}
  .intro{padding:22px 0}
  .lede p{font-size:15px}
  .workspace{grid-template-columns:100%;gap:2px}
  .search input{font-size:16px}
  .filters{margin:8px 0 10px}
  .choices{gap:6px}
  .option{display:flex;align-items:center;gap:12px;padding:10px 12px;border-radius:8px}
  .option strong{font-size:14px;margin:0}
  .minirow{gap:7px;flex-shrink:0}
  .method{margin:8px 0;border:0}
  .method summary{padding:7px 2px}
  article{padding:20px 16px}
  dl{display:block}
  dd{margin-bottom:12px}
  dt{margin-bottom:3px}
  .method dl{display:grid}
  .method dd{margin:0}
  .judgment{padding:12px 14px}
  select{max-width:45vw;padding:6px}
}
@media print{
  body{background:#fff}
  .controls,.period,.orbit{display:none}
  .workspace,article[hidden]{display:block!important}
  article{box-shadow:none}
  .run[hidden]{display:none}
  .steps,.review,.source{-moz-column-break-inside:avoid;break-inside:avoid}
}
"""

_JS = """
(() => {
  const runs = [...document.querySelectorAll('.run')];
  if (!runs.length) return;
  runs.forEach(run => {
    const input = run.querySelector('input');
    const filters = [...run.querySelectorAll('[data-filter]')];
    const opts = [...run.querySelectorAll('.option')];
    const pages = [...run.querySelectorAll('article')];
    const content = pages.map(p => p.textContent.toLowerCase());
    const message = run.querySelector('.empty[hidden]');
    const count = run.querySelector('output');
    let active = 0, status = '';
    const refresh = () => {
      const term = input.value.trim().toLowerCase();
      let matches = 0;
      opts.forEach((button, i) => {
        button.hidden = (status !== '' && status !== button.dataset.status) ||
          !content[i].includes(term);
        if (!button.hidden) matches++;
      });
      if (!opts[active] || opts[active].hidden) active = opts.findIndex(b => !b.hidden);
      filters.forEach(b => b.setAttribute('aria-pressed', b.dataset.filter === status));
      opts.forEach((b, i) => {
        b.setAttribute('aria-pressed', active === i);
        pages[i].hidden = i !== active;
      });
      count.textContent = matches + ' / ' + opts.length;
      message.hidden = matches > 0 || opts.length === 0;
    };
    opts.forEach((b, i) => b.addEventListener('click', () => {
      active = i;
      refresh();
      if (matchMedia('(max-width: 760px)').matches) pages[i].scrollIntoView({ block: 'start' });
    }));
    filters.forEach(b => b.addEventListener('click', () => {status = b.dataset.filter; refresh();}));
    input.addEventListener('input', refresh);
    refresh();
  });
  const select = document.querySelector('select');
  const change = () => runs.forEach((run, i) => {run.hidden = i !== select.selectedIndex;});
  select.addEventListener('change', change);
  change();
  document.documentElement.classList.add('active');
})();
"""


def _digest(text: str) -> str:
    return base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")


def render(runs: list[dict], demo: bool = False) -> str:
    """Render newest-first archives, with usable native content even without JS."""
    demo_note = '<b class="demo">示例数据 · 未调用三家 API</b>' if demo else ""
    periods = "".join(f'<option>{_e(run["date"])} · 第 {len(runs)-i} 期</option>'
                      for i, run in enumerate(runs))
    sections = "".join(_run(run) for run in runs)
    if not sections:
        sections = '<h1>创业需求圆桌</h1><p class="empty">暂无已完成的圆桌记录。</p>'
    return f"""<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="跟踪创业需求、买家证据、替代方案和每周验证计划。">
<meta name="theme-color" content="#12634e">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; style-src 'sha256-{_digest(_STYLE)}'; script-src 'sha256-{_digest(_JS)}'">
<title>创业需求圆桌{' · 示例' if demo else ''}</title><style>{_STYLE}</style>
</head><body>
<header>
  <div class="brand">
    <svg width="29" height="29" viewBox="0 0 32 32" aria-hidden="true">
      <circle cx="16" cy="11" r="10" fill="#1a755e"/>
      <circle cx="11" cy="20" r="10" fill="#cd8948" opacity=".82"/>
      <circle cx="21" cy="20" r="10" fill="#4f839e" opacity=".85"/>
      <circle cx="16" cy="17" r="3" fill="#fff"/>
    </svg>
    创业研究室 <span>VENTURE REVIEW</span>
  </div>
{demo_note}
  <label class="period"><span>圆桌档案</span>
    <select aria-label="切换圆桌日期">{periods}</select>
  </label>
</header>
<main>{sections}</main>
<script>{_JS}</script></body></html>
"""


_START, _END = "<!-- VENTURE:START -->", "<!-- VENTURE:END -->"


class _Markers(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []

    def handle_comment(self, data):
        text = f"<!--{data}-->"
        if text in (_START, _END):
            self.found.append(text)


def inject(existing: str, html: str) -> str:
    """Replace one explicit comment-delimited region, preserving all outside text."""
    markers = _Markers()
    markers.feed(existing)
    markers.close()
    if (markers.found != [_START, _END] or existing.count(_START) != 1
            or existing.count(_END) != 1):
        raise ValueError("创业 HTML 需要顺序正确且唯一的 <!-- VENTURE:START --> 与 <!-- VENTURE:END --> 注释")
    start = existing.index(_START) + len(_START)
    end = existing.index(_END)
    frame = ('\n<iframe title="创业需求圆桌" width="100%" height="920" '
             'style="display:block;border:0;width:100%;height:90vh;min-height:540px" '
             'sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox" '
             'referrerpolicy="no-referrer" '
             f'srcdoc="{escape(html, quote=True)}"></iframe>\n')
    return existing[:start] + frame + existing[end:]
