"""Self-contained Chinese review archive. The model never writes HTML or JavaScript."""
from __future__ import annotations

import base64
import hashlib
from html import escape
from html.parser import HTMLParser

from sources import safe_url
import brief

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


def _card(item: dict, n: int, issue: int) -> str:
    reviews = "".join(_review(r) for r in item["reviews"]) or "<p>未提供复审意见</p>"
    sources = "".join(_evidence(s) for s in item["evidence"]) or "<p>暂无可展示的来源</p>"
    response = ""
    if item.get("response"):
        response = (f'<div class="review"><h3>提案方复答 · {_name(item["author"])}</h3>'
                    f'<p>{_e(item["response"])}</p></div>')
    return f"""<article id="report-{issue}-{n}" tabindex="-1" aria-labelledby="title-{issue}-{n}">
      <div class="meta"><span class="index">{n:02}</span>{_badge(item['status'])}
        <span>{_name(item['author'])} 提案</span></div>
      <h2 id="title-{issue}-{n}">{_e(item['title'])}</h2>
      <p class="buyer"><b>可能付款的人</b>{_e(item['buyer'])}</p>
      <div class="judgment"><h3>为什么这样判断</h3><p>{_e(item['reason'])}</p></div>
      <dl>
        <dt>遇到的麻烦</dt><dd>{_e(item['pain'])}</dd>
        <dt>关键质疑</dt><dd>{_e(item['challenge'])}</dd>
        <dt>AI 替代风险</dt><dd>{_e(item['ai_risk'])}</dd>
        <dt>判断变化</dt><dd>{_e(item['change'])}</dd>
      </dl>
      <div class="steps">
        <section><h3>怎么验证</h3><p>{_e(item['experiment'])}</p></section>
        <section><h3>什么情况停</h3><p>{_e(item['stop'])}</p></section>
      </div>
      <details><summary>交叉质疑 <span>{len(item['reviews'])}</span></summary>{reviews}{response}</details>
      <details><summary>原文与反证 <span>{len(item['evidence'])}</span></summary>
        <p class="note">引文可回到来源核查。片段匹配不保证结论成立，报价、意向和团队实收须分开记录。</p>
        {sources}</details>
      <footer>候选编号　{_e(item['id'])}<button type="button" class="back">返回候选目录 ↑</button></footer>
    </article>"""


def _run(run: dict, issue: int) -> str:
    if run.get("id") == "review-05" and run.get("layout") == "price-check":
        return '<section class="run editorial">' + brief.render(run) + "</section>"
    cards = run["cards"]
    if run.get("id") == "review-05":
        badge, diagram = "研究复审", _ROUTE
    elif run.get("id") == "research-01":
        badge = "公开资料复审"
        diagram = _ORBIT.replace(">GPT<", ">需求<").replace(">Claude<", ">经营<").replace(">Gemini<", ">技术<")
    else:
        badge, diagram = _name(run["chair"]) + " 主持", _ORBIT
    methods = "".join(f"<dt>{_name(k)}</dt><dd>{_e(v)}</dd>" for k, v in run["models"].items())
    passed = "".join(f"<dt>{_name(n)} 弃权</dt><dd>{_e(v)}</dd>" for n, v in run.get("abstained", {}).items())
    queries = "".join(f"<li>{_e(q)}</li>" for q in run["queries"])
    options = "".join(
        f'<button type="button" class="option" aria-controls="report-{issue}-{n}" data-status="{_e(card["status"])}">'
        f'<span class="minirow"><span class="index">{n:02}</span>{_badge(card["status"])}</span>'
        f'<strong>{_e(card["title"])}</strong>'
        f'</button>' for n, card in enumerate(cards, 1))
    filters = "".join(
        f'<button type="button" data-filter="{_e(s)}">{_e(s or "全部")}'
        f'<span>{sum(not s or card["status"] == s for card in cards)}</span></button>'
        for s in ("", "试访", "待查", "搁置"))
    articles = "".join(_card(c, i, issue) for i, c in enumerate(cards, 1))
    empty = '<p class="empty">本期没有候选需求。</p>' if not cards else ""
    return f"""<section class="run">
      <div class="intro">
        <div class="lede">
          <div class="meta"><span class="issue">NO. {issue:02}</span> <time>{_e(run["date"])}</time>
            <span class="divider"></span><span>{badge}</span>
            <span class="divider"></span><span>{len(cards)} 项候选</span></div>
          <h1>创业需求圆桌</h1><p>{_e(run["summary"])}</p>
        </div>
        {diagram}
      </div>
      <div class="workspace">
        <aside>
          <div class="controls">
            <div class="caption"><b>候选目录</b><output aria-live="polite"></output></div>
            <label class="search">
              <svg width="18" height="18" viewBox="0 0 20 20" fill="none" stroke="currentColor"
                stroke-width="1.6" aria-hidden="true"><circle cx="8" cy="8" r="5.5"/>
                <path d="M12 12l5 5"/></svg>
              <input type="search" placeholder="搜索需求、买家或证据" aria-label="搜索本期报告">
            </label>
            <div class="filters" role="group" aria-label="按判断筛选">{filters}</div>
            <div class="choices" role="group" aria-label="选择候选">{options}</div>
          </div>
          <details class="method"><summary>评审与检索记录</summary>
            <dl>{methods}{passed}<dt>来源</dt><dd>{_e(run["source_mode"])}</dd>
            <dt>期号</dt><dd>{_e(run["id"])}</dd></dl>
            <b>检索词</b><ul>{queries}</ul>
          </details>
        </aside>
        <div class="content">{empty}{articles}
          <p class="empty" hidden>没有符合条件的候选。<button type="button" class="reset">清除筛选</button></p>
        </div>
      </div>
    </section>"""


# A print-friendly illustration of the three procurement checks. Static paths
# keep the page self-contained, including in the sandboxed archive.
_THREADS = "".join(
    f'<path d="M0 {64+t*4} Q42 {64-t*4} 74 64 C125 {64+t*7} 152 {27+t*4} 216 64 '
    f'S313 {104-t*7} 358 64 Q401 {32+t*4} 432 {43+t*6}"/>'
    for t in range(-6, 7))
_ROUTE = f"""<svg class="route" viewBox="0 0 432 153" role="img" aria-label="找付款方，查能否拆购，对照自建">
  <g fill="none" stroke="#377b69" stroke-width="1" opacity=".46">{_THREADS}</g>
  <g stroke="#a7bcb1" stroke-dasharray="2 4"><path d="M74 2V114M216 2V114M358 2V114"/></g>
  <g stroke="#f8f8f3" stroke-width="5" fill="#125846">
    <circle cx="74" cy="64" r="25"/><circle cx="216" cy="64" r="25"/>
    <circle cx="358" cy="64" r="25" fill="#a9562b"/>
  </g>
  <g fill="none" stroke="white" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round">
    <circle cx="71" cy="59" r="4"/><path d="M63 72q1-7 8-7t8 7M80 59h5m-2.5-2.5v5"/>
    <path d="M205 64h5q5 0 5-6h11m-3-3 3 3-3 3M210 64q5 0 5 6h11m-3-3 3 3-3 3"/>
    <path d="M348 68v-9h7v9zm13 0V55h7v13zm-15 5h24"/>
  </g>
  <g text-anchor="middle" fill="#214239" font-size="16" font-weight="650">
    <text x="74" y="134">找付款方</text><text x="216" y="134">查能否拆购</text>
    <text x="358" y="134">对照自建</text>
  </g>
</svg>"""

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
:root{--ink:#172f29;--muted:#53675f;--line:#d5ddd5;--green:#105c49;--tint:#eef5ef;--paper:#f8f8f3;
 --mono:ui-monospace,"SFMono-Regular",Consolas,monospace;--serif:"Songti SC","STSong","Noto Serif CJK SC",serif}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.65 system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
main,header{max-width:1184px;width:92%;margin:auto}
[hidden]{display:none!important}
button,input,select{font:inherit;color:inherit}
button,select,summary{cursor:pointer}
button{padding:0;background:none;border:0}
a{color:var(--green);text-decoration-thickness:1px;text-underline-offset:4px}
a:hover{text-decoration-thickness:2px}
:focus-visible{outline:3px solid #337cbb;outline-offset:3px}
h1,h2,h3,p,dl,dd,blockquote{margin:0}
h1,h2{line-height:1.32;letter-spacing:-.035em}
h1{font:700 clamp(34px,4.35vw,54px)/1.35 var(--serif);margin:11px 0 14px;letter-spacing:.04em}
h1:after{content:"";display:inline-block;vertical-align:.04em;margin-left:.18em;width:.17em;height:.17em;background:#b25d31}
h2{font-size:clamp(22px,2.4vw,30px);margin:13px 0 8px;letter-spacing:.005em;text-wrap:balance}
h3{font-size:14px;color:var(--green);margin-bottom:3px}
header,.brand,.period,.demo,.intro,.meta,.caption,.review-top,.minirow,.search,.filters{display:flex;align-items:center}
header{min-height:74px;justify-content:space-between;gap:12px;border-bottom:1px solid #afbeb3;padding:15px 0}
.brand{gap:11px;font-size:17px;letter-spacing:.03em;font-weight:750}
.brand span{font:600 11px var(--mono);letter-spacing:.15em;color:var(--muted);border-left:1px solid var(--line);padding-left:12px}
.demo{font-size:13px;font-weight:650;line-height:1.6;background:#fbedcc;color:#714812;border-radius:6px;padding:6px 12px}
.period{gap:10px;color:var(--muted);font-size:13px}
select{font-weight:600;max-width:210px;border:1px solid var(--line);border-radius:7px;padding:7px 10px;background:#fff;color:var(--ink)}
.intro{justify-content:space-between;gap:5%;padding:36px 0 38px}
.route{width:37%;flex:none}
.issue{font:700 12px var(--mono);letter-spacing:.05em;background:var(--green);color:white;padding:4px 8px;border-radius:3px}
.lede{max-width:780px}
.meta{gap:12px;color:var(--muted);font-size:13px;flex-wrap:wrap}
time,.index,.caption output{font-variant-numeric:tabular-nums}
time,.index{font-weight:700;color:var(--green)}
.divider{width:3px;height:3px;border-radius:50%;background:#95a9a0}
.lede p{line-height:1.85;color:#3e544c;font-size:16px;text-wrap:pretty}
.orbit{width:27%;flex-shrink:0;max-height:182px}
.workspace{display:grid;grid-template-columns:minmax(276px,28%) minmax(0,1fr);gap:32px;align-items:start;margin-bottom:60px}
.caption,.review-top{justify-content:space-between}
.caption{margin:2px 0 12px}
.caption b{font-size:18px;letter-spacing:.04em}
.caption output{font-family:var(--mono)}
.caption output,.note,footer,.buyer,.method{color:var(--muted);font-size:13px}
.search,article,.empty{background:#fff;border:1px solid var(--line);border-radius:10px}
.search{gap:10px;padding:10px 14px;color:var(--muted);border-radius:8px}
.search:focus-within{border-color:var(--green);box-shadow:0 0 0 2px #12634e33}
.search input{background:none;border:none;outline:none;min-width:0;width:100%;font-size:14px;padding:0}
.search input::-moz-placeholder{color:#657771}
.search input::placeholder{color:#657771}
.filters{gap:4px;margin:12px 0 16px}
.filters span{font:12px var(--mono);margin-left:5px}
.filters button{flex:1;border-radius:6px;font-size:14px;padding:7px 0;color:var(--muted)}
.filters button:hover,.option:hover{background:#eef2ee}
.filters button[aria-pressed=true]{background:#214d43;color:white}
.choices{display:grid;gap:3px}
.option{text-align:left;display:block;width:100%;padding:14px 16px;border-top:1px solid var(--line);position:relative}
.option[aria-pressed=true]:after{content:"→";position:absolute;right:16px;top:11px;font-size:17px;color:var(--green)}
.option[aria-pressed=true]{border-color:transparent;box-shadow:inset 3px 0 0 var(--green);border-radius:0 8px 8px 0;background:#e2eee5;color:#103e33}
.minirow{gap:10px}
.index{white-space:nowrap;flex-shrink:0;letter-spacing:.07em;font:600 13px var(--mono)}
.option strong{display:block;margin:6px 0 0;font-size:16px;line-height:1.5}
.badge{padding:2px 9px;border-radius:5px;white-space:nowrap;font-size:12px;font-weight:700}
.green{background:#d9eee3;color:#0d6449}
.yellow{background:#f9ecd0;color:#83540e}
.grey{background:#e9edec;color:#50605d}
.pink{background:#fbe2de;color:#953e32}
article{padding:clamp(22px,2.75vw,36px);box-shadow:0 4px 20px #18382a06;margin-bottom:20px}
article,.controls{scroll-margin-top:14px}
article:focus-visible{outline:2px solid #487a6b}
.buyer{font-size:15px}
.buyer b{margin-right:12px;font-size:13px;color:var(--green);font-weight:700}
.judgment{background:var(--tint);padding:16px 20px;border-radius:6px;margin:22px 0;line-height:1.8}
dl{display:grid;grid-template-columns:88px minmax(0,1fr);gap:17px 15px;margin:25px 0;line-height:1.8}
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
footer{border-top:1px solid var(--line);padding-top:14px;font-size:12px;display:flex;justify-content:space-between;align-items:center}
.back,.reset{color:var(--green);font-weight:650;font-size:14px;padding:6px 0}
.back:hover,.reset:hover{text-decoration:underline;text-underline-offset:4px}
.empty{color:var(--muted);padding:35px 20px;text-align:center}
html:not(.active) .back,html:not(.active) .controls,html:not(.active) .period{display:none}
html:not(.active) .workspace{display:block}
@media(max-width:920px){
  .workspace{gap:16px;grid-template-columns:245px minmax(0,1fr)}
  .brand span{display:none}
  .steps{grid-template-columns:1fr}
  dl{gap:12px 14px}
}
@media(max-width:760px){
  header{min-height:58px;flex-wrap:wrap;gap:10px}
  .demo{order:3;width:100%;justify-content:center}
  .period{gap:6px}
  .period>span{display:none}
  .brand{font-size:15px;gap:7px}
  .brand svg{width:25px}
  .orbit,.caption,.option[aria-pressed=true]:after{display:none}
  .intro{display:block;padding:20px 0}
  .route{display:block;width:100%;max-width:330px;margin:10px auto 0}
  .meta{gap:8px;font-size:12px}
  .issue{font-size:11px}
  h1{margin:8px 0}
  .lede p{font-size:15px}
  .workspace{grid-template-columns:100%;gap:2px}
  .search input{font-size:16px}
  .filters{margin:8px 0 10px}
  .choices{gap:6px}
  .option{display:flex;align-items:center;gap:12px;padding:10px 12px;border-radius:0}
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
  .controls,.period,.orbit,.back,.empty[hidden],.reset{display:none}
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
    if (run.classList.contains('editorial')) return;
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
      if (matchMedia('(max-width: 760px)').matches || pages[i].getBoundingClientRect().top < 0) {
        pages[i].scrollIntoView({ block: 'start' });
      }
      pages[i].focus({preventScroll: true});
    }));
    filters.forEach(b => b.addEventListener('click', () => {status = b.dataset.filter; refresh();}));
    run.querySelector('.choices').addEventListener('keydown', event => {
      const visible = opts.filter(b => !b.hidden);
      const i = visible.indexOf(event.target);
      if (i < 0 || event.ctrlKey || event.altKey || event.metaKey) return;
      const last = visible.length - 1;
      const to = {ArrowDown: i === last ? 0 : i + 1, ArrowUp: i === 0 ? last : i - 1, Home: 0, End: last};
      if (typeof to[event.key] === "number") {
        event.preventDefault();
        visible[to[event.key]].focus();
      }
    });
    run.querySelectorAll('.back').forEach(b => b.addEventListener('click', () => {
      run.querySelector('.controls').scrollIntoView({block: 'start'});
      opts[active].focus();
    }));
    message.querySelector('button').addEventListener('click', () => {
      input.value = status = '';
      refresh();
      input.focus();
    });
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


_STYLE += brief.CSS
_JS += brief.JS


def _digest(text: str) -> str:
    return base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")


def render(runs: list[dict], demo: bool = False) -> str:
    """Render newest-first archives, with usable native content even without JS."""
    demo_note = '<b class="demo">示例数据 · 未调用三家 API</b>' if demo else ""
    periods = "".join(f'<option>{_e(run["date"])} · 第 {len(runs)-i} 期</option>'
                      for i, run in enumerate(runs))
    sections = "".join(_run(run, len(runs) - i) for i, run in enumerate(runs))
    if not sections:
        sections = '<h1>创业需求圆桌</h1><p class="empty">暂无已完成的圆桌记录。</p>'
    title = "批发调价后查错单 · 创业研究室" if runs and runs[0].get("layout") == "price-check" else "创业需求圆桌"
    return f"""<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="看懂想解决的问题、可能付款的人、已有证据，以及下一步怎样验证。">
<meta name="theme-color" content="#12634e">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; style-src 'sha256-{_digest(_STYLE)}'; script-src 'sha256-{_digest(_JS)}'">
<title>{title}{' · 示例' if demo else ''}</title><style>{_STYLE}</style>
</head><body>
<header>
  <div class="brand">
    <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true">
      <path fill="#12604d" d="M1 3h13c0 7 2 11 6 14l-5 12C8 25 1 17 1 3Z"/>
      <path fill="#408975" d="M31 3H18c0 6 1 9 4 12 6-3 9-7 9-12Z"/>
      <circle fill="#c06732" cx="23" cy="24" r="5.5"/>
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
