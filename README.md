# 每日简报 Daily Brief

每天自动抓取新闻、Hacker News、Reddit、Google 趋势和 YouTube，整理成一个专属网页。
英文内容保持英文，中文内容保持中文。

- 网址：https://felan858.github.io/daily-brief/
- 运行：GitHub Actions，每天美东时间早上 6 点左右自动跑，电脑关机也没关系
- 往期：网页右上角“往期”

## 三种整理方式（自动选择）

1. **免费模式（默认，不用 AI，不用任何设置）**
   把不同媒体讲同一件事的报道归在一起；“今日最重要”按报道的媒体数量排序；摘要是原文导语。
2. **Gemini（免费额度，不用绑卡）**
   在仓库 Settings → Secrets and variables → Actions 里添加 GEMINI_API_KEY 后自动启用：
   AI 合并事件、写 2–3 句摘要、判断重要性、追踪进展。
   Key 在 https://aistudio.google.com/apikey 用谷歌账号免费创建。
   注意：免费额度下，谷歌可能会用请求内容（这里就是公开新闻标题）改进他们的产品。
3. **Claude（付费）**
   添加 ANTHROPIC_API_KEY 后启用（同时有两个 key 时优先用 Gemini，可在 config.yaml 的 provider 里改）。

AI 调用失败（比如额度用完）时会自动退回免费模式，网页照常更新。

## 常用操作

**手动更新一次**：仓库 Actions → 左边选 Daily Brief → Run workflow。

**想加 / 删来源**：只改 config.yaml。RSS 加一行 name / url / category；YouTube 加频道的 @handle。
抓取失败的来源会自动跳过，网页底部会列出来。

**想改更新时间**：改 .github/workflows/daily.yml 里的 cron（UTC 时间）。

**Actions 报错 “Permission denied / 403” 无法 push**：
Settings → Actions → General → Workflow permissions 选 Read and write permissions，保存后重跑。

**网页是公开的吗？** 网址是公开的，但不会出现在搜索引擎里（已设置 noindex），别人不知道网址就找不到。

## 本地运行（可选）

    pip install -r requirements.txt
    python -m brief.main            # 有 GEMINI_API_KEY 环境变量就用 Gemini
    python -m brief.main --no-ai    # 强制免费模式
    open docs/index.html

## 目录结构

    config.yaml              来源和参数配置
    brief/fetch.py           抓 RSS（新闻 / Reddit / HN / 趋势）
    brief/youtube.py         抓 YouTube 频道最新视频 + 字幕
    brief/cluster.py         免费模式：不用 AI 的归类和排序
    brief/llm.py             AI 接口（Gemini / Claude）
    brief/summarize.py       AI 合并事件、写摘要、分类、排序
    brief/render.py          生成网页
    brief/main.py            入口
    data/briefs/             每天的简报数据（JSON）
    data/history.json        最近 7 天的事件，用来避免重复、追踪进展
    docs/                    生成的网页（GitHub Pages 从这里发布）
