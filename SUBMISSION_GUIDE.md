# VeriMesh (溯源智核) — 参赛指南与路演模板

本项目已全面升级为 **VeriMesh（溯源智核）** —— 面向跨境金融合规与科创情报的 **开放式多源核验智能体（Conflict-Auditing & Provenance-First Agent）**。

---

- **已部署公网地址**：`https://verimesh.onrender.com/`
- **GitHub 开源仓库**：`https://github.com/ruiouo/verimesh`

## 一、 可直接报名的比赛网址与截止时间

1. **「智赋香江」AI 智能体应用大赛（Hong Kong AI Agents Challenge）**
   - **官方主页与报名入口**：https://www.cyberport.hk/file/news/hong-kong-ai-agent-challenge-agents-in-actions/
   - **报名截止**：**2027 年 1 月 3 日**
   - **推荐赛道**：**金融与商业赛道**（主报） / **开放赛道**（备选）
   - **提交要点**：先在线填写报名表，收到确认邮件编号后，按邮件指引提交方案说明与原型演示。

2. **Devpost：Open Agentic Web Challenge**
   - **官方搜索/活动页**：https://devpost.com/hackathons （站内搜索 `Open Agentic Web Challenge` 直达）
   - **合规端点**：本项目已在 FastAPI 挂载 `GET /agent-manifest.json`、`GET /.well-known/agent.json`、`GET /verimesh.network.json`、`GET /links.json`、`GET /SKILL.md` 与外部智能体调用端点 `POST /api/v1/agent/invoke`。
   - **提交截止**：**2027 年 1 月 11 日 16:00 UTC**
   - **提交要点**：公开可访问网页 + 项目介绍 + 截图 + **2 分钟以内**开发者讲解演示视频（上传至 YouTube，勿用侵权背景音乐）。

3. **魔搭社区 (ModelScope) Skills / MCP 开放生态**
   - **社区官网**：https://modelscope.cn （可将 `SKILL.md` 与 `src/mcp_server.py` 直接作为标准化 MCP Skill 发布）

---

## 二、 本地启动与测试命令

```powershell
cd E:\03_Projects\VeriMesh
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

在 `.env` 中填入你的 `DEEPSEEK_API_KEY`（或 `GEMINI_API_KEY`），然后启动：

```powershell
uvicorn src.app:app --reload --port 8000
```

打开 `http://localhost:8000` 即可使用（页面内置了中英文 HKMA 稳定币核验一键预设按钮，右上角可点击查看 `/agent-manifest.json`）。

---

## 三、 2 分钟路演演示脚本（直接照着录屏念即可）

- **测试问题（英文 / Devpost）**：
  `Verify Hong Kong's stablecoin issuer licensing minimum capital requirements and reserve rules under HKMA's framework, and flag any discrepancies between official guidelines and media summaries.`
- **测试问题（中文 / 智赋香江）**：
  `核验香港金管局（HKMA）稳定币发行人牌照的最低资本要求与储备资产规定，并对比官方指引与第三方媒体报道中是否存在口径差异。`

1. **0:00 – 0:20 开场痛点**：展示 VeriMesh 主界面，说明传统 AI 搜索遇到口径冲突容易产生幻觉，而 VeriMesh 是基于 FastAPI + MCP 构建的多源事实验证引擎。
2. **0:20 – 0:45 实操与开放协议**：点击预设问题并运行，顺手展示 `GET /agent-manifest.json` 标签页，体现 Open Agentic Web 的开放发现能力。
3. **0:45 – 1:25 实时协作与冲突溯源**：展示顶部 `Planner → Web Researcher (MCP) → Verifier` 实时进度条与 MCP 工具日志；报告生成后，重点展示核验对比表中的 `✅ Consensus / ⚠️ Conflict`，并点击正文 `[1]` 徽章触发右侧证据卡高亮与 Tier 权威等级展示。
4. **1:25 – 1:50 总结收尾**：总结跨境金融尽调与科研核验价值，展示 GitHub / 在线 Demo 地址。
