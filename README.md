# 每日简报 Daily Brief

每天自动抓取新闻、Reddit、Hacker News、Google 趋势和 YouTube，由 Claude 合并成“事件”、写摘要、排重要性，
生成一个你专属的网页。英文内容保持英文，中文内容保持中文。

- 运行：GitHub Actions，每天美东时间早上 6 点左右自动跑，电脑关机也没关系
- 网址：https://felan858.github.io/daily-brief/
- 往期：网页右上角“往期”

---

## 一次性设置（约 10 分钟）

### 1. 建仓库
1. 注册 / 登录 <https://github.com>
2. 右上角 **+ → New repository**，名字填 daily-brief，选 **Public**（免费账号的 GitHub Pages 需要公开仓库），点 **Create repository**
3. 在新仓库页面点 **uploading an existing file**，把解压后的**所有文件和文件夹**拖进去，点 **Commit changes**

> ⚠️ 网页上传有时会漏掉以点开头的 .github 文件夹。上传后检查仓库里有没有 .github/workflows/daily.yml；
> 如果没有：点 **Add file → Create new file**，文件名输入 .github/workflows/daily.yml，把本地同名文件的内容粘贴进去，提交。

### 2. 填 Claude API key（AI 摘要用）
1. 到 <https://console.anthropic.com> 注册并创建 API key（按用量付费）
2. 仓库 **Settings → Secrets and variables → Actions → New repository secret**
3. Name 填 ANTHROPIC_API_KEY，Secret 粘贴你的 key，保存

> 不填也能运行：网页会显示各来源的原始标题（没有合并和摘要）。

### 3. 打开网页
仓库 **Settings → Pages** → Source 选 **Deploy from a branch** → Branch 选 main，文件夹选 /docs → **Save**

### 4. 手动跑第一次
仓库 **Actions** → 左边选 **Daily Brief** → **Run workflow**。几分钟后打开
https://felan858.github.io/daily-brief/ 就能看到第一份简报。之后每天自动更新。

---

## 常见问题

**Actions 报错 “Permission denied / 403” 无法 push**
Settings → Actions → General → Workflow permissions 选 **Read and write permissions**，保存后重跑。

**想加 / 删来源**
只改 config.yaml。RSS 加一行 name / url / category；YouTube 加频道的 @handle。抓取失败的来源会自动跳过，网页底部会列出来。

**想改推送时间**
改 .github/workflows/daily.yml 里的 cron（用 UTC 时间）。

**网页是公开的吗？**
网址是公开的，但不会出现在搜索引擎里（已设置 noindex），别人不知道网址就找不到。

**AI 费用大概多少？**
每天调用一次 Claude，按 token 计费；默认用 Sonnet，想更省可在 config.yaml 改成 Haiku。具体价格以 Anthropic 官网为准。

---

## 本地运行（可选）

    pip install -r requirements.txt
    export ANTHROPIC_API_KEY=sk-...      # 可选
    python -m brief.main                 # 或 python -m brief.main --no-ai
    open docs/index.html

## 目录结构

    config.yaml              来源和参数配置
    brief/fetch.py           抓 RSS（新闻 / Reddit / HN / 趋势）
    brief/youtube.py         抓 YouTube 频道最新视频 + 字幕
    brief/summarize.py       Claude 合并事件、写摘要、分类、排序
    brief/render.py          生成网页
    brief/main.py            入口
    data/briefs/             每天的简报数据（JSON，以后做搜索/问答可用）
    data/history.json        最近 7 天的事件，用来避免重复、追踪进展
    docs/                    生成的网页（GitHub Pages 从这里发布）
