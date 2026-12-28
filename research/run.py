"""Run locally or on a trusted scheduled runner. No API keys are required for the demo."""
from datetime import datetime, UTC
from pathlib import Path
import os
import argparse
import tempfile
import json
import sys
import board
import meeting
import providers
import sources

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def as_json(data):
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def save(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix=".research-", dir=path.parent, mode="w",
                                     encoding="utf-8", delete=False) as temp:
        temp.write(text)
    tmp = Path(temp.name)
    try:
        tmp.chmod(0o644)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def layout(root, html):
    template = root / "template.html"
    if not template.exists():
        return html
    return board.inject(template.read_bytes().decode("utf-8"), html)


def run(mode, root=ROOT):
    day = datetime.now(UTC).date().isoformat()
    if mode == "demo":
        demo = read(root / "sample.json")
        page = layout(root, board.render([demo], demo=True))
        save(root / "demo/index.html", page)
        print("示例已生成 demo/index.html。无外部调用。")
        return
    paths = sorted((root / "archive").glob("????-??-??.json"), reverse=True)
    reports = [read(p) for p in paths[:24]]
    # Editorial reviews do not consume an automatic run or its daily id.
    for name in ("review-05.json", "initial.json"):
        path = root / name
        if path.exists():
            reports.append(read(path))
    reports = sorted(reports, key=lambda r: r["date"], reverse=True)[:24]
    if mode in ("live", "rebuild"):
        layout(root, "")  # reject broken user templates before any paid operations
        if mode == "rebuild" or any(p.stem == day for p in paths):
            meeting.need(reports, "没有可用于重建的归档")
            save(root / "site/index.html", layout(root, board.render(reports)))
            print("已从存档重建 site/index.html，未重复调用模型。")
            return
    if mode in ("live", "ping"):
        providers.preflight()
        if mode == "ping":
            for n in providers.NAMES:
                result = providers.ask(n, "Return the JSON object with a single key ok set to true.",
                                       'Return {"ok":true} as JSON.', max_tokens=1000)
                meeting.need(result.get("ok") is True, "接口探测返回值不符合预期")
                print(n + " API OK")
            return
    config = read(root / "config.json")
    feedback = read(root / "feedback.json")
    meeting.need(isinstance(feedback, list) and len(feedback) <= 16 and
                 all(isinstance(t, str) and 0 < len(t) <= 200 for t in feedback),
                 "反馈需为最多 16 条已脱敏且允许外发的短句，每条不超过 200 字")
    web = bool(os.getenv("TAVILY_API_KEY", "").strip())
    if mode == "scan" and web:
        raise meeting.Rejected("scan 只支持免费模式，请在当前进程取消 TAVILY_API_KEY")
    batches = meeting.collect(config, meeting.slot(day), web, sources.search)
    print("近期材料数量", [len(b) for b in batches.values()])
    if mode == "scan":
        save(root / "scan/leads.json", as_json(batches))
        print("仅采集，未调用模型。原始材料仅供本地核查。")
        return
    meeting.need(mode == "live", "未知模式")
    item = meeting.deliberate(config, reports, feedback, day, web, batches, index=len(paths))
    html = layout(root, board.render([item, *reports[:23]]))
    save(root / "archive" / (day + ".json"), as_json(item))
    save(root / "site/index.html", html)
    print(f"通过结构和引文检查，已保存 {day} 的归档与页面。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["demo", "scan", "ping", "live", "rebuild"])
    try:
        run(parser.parse_args().mode)
    except (meeting.Rejected, providers.ProviderError, RuntimeError) as exc:
        print("停止本次运行。", str(exc), file=sys.stderr)
        sys.exit(1)
    except (TypeError, ValueError, KeyError, OSError, IndexError, RecursionError) as exc:
        print("运行中断，请检查配置、存档、目录权限和 HTML 标记。", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
