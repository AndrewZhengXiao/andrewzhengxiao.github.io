# 创业需求圆桌

公开首页包含人工整理的首期 `research/initial.json`、后续复审 `research/review-05.json` 和以 UTC 日期命名的自动研究 `research/archive/*.json`。同日先展示自动研究，再展示复审和首期。复审不占自动研究的每日名额，不触发模型调用。访问 [线上首页](https://aihustar.net/) 可切换最近 24 期，旧期保留在版本库。不要把个人信息、客户材料、未发布产品、密钥、原始订单或反馈放到此公共仓库。

## 本地生成

从仓库根目录使用 Python 3.12 标准库和现有 Node 工具。

```sh
(cd research && python3 -m unittest discover -v)
python3 research/run.py rebuild
cp research/site/index.html index.html
npm ci
npm run build
cmp index.html dist/index.html
```

网页中的样式和脚本带内容安全策略校验。若修改了构建环境或 CSS，确保生产构建没有改写它们。保持 public/CNAME 不变。推送 main 会运行原有的 Deploy to GitHub Pages 工作流。

## 可选自动研究

默认未启用自动研究。进入 Actions 中的 Venture research，从默认分支手动运行 demo 或 scan 测试样例或公开讨论检索。三家模型调用应先用 Actions Secrets 配置 ANTHROPIC_API_KEY、OPENAI_API_KEY、GEMINI_API_KEY。可另配 TAVILY_API_KEY 启用全网检索。只用 Hacker News 的单站结果不能达到试访所需的跨站反证门槛。模型名分别可用 CLAUDE_MODEL、GPT_MODEL、GEMINI_MODEL 仓库变量覆盖。

ping 会发起三次小额 API 探测。live 完整运行最多十次模型请求和六次搜索，重试另计。成功后写回公开页面并触发发布。同一天已有自动生成的档案时只重建。任何模型调用失败、引文对不上或历史文件发生冲突时，工作流中止。只能校验片段是否出现，无法验证来源独立性或真实交易。公开前须了解信息许可、API 数据流、自动发布与 API 费用。需限制仓库写入者，不要让未经审查的代码接触密钥。

确认需要自动发布后，将 Actions 仓库变量 VENTURE_ENABLED 设为 true。计划时间为周一、周四 01:17 UTC。删除变量或改为 false 可停止后续定时任务。手动 live 仍可执行。

## 需求解读页

第二期复审采用 `review-05.json` 中的 `layout=price-check`。这期先展示一张虚构的核价单、公开依据、访谈分支与停止条件，再并排比较四项候选。修改首屏示例或问题请编辑 `brief.html`。修改候选请同步维护该期数据的 `plain` 字段与证据编号。示例必须与真实客户记录和交易证据区分。

`brief.py` 只将经转义的文字与已检查的 HTTPS 链接填入固定模板。`brief.css` 和 `brief.js` 由生成器嵌入并计算内容安全策略摘要。历史及自动调研继续使用原有结构。发布前按上方“本地生成”命令重建，勿单改根目录 HTML。
