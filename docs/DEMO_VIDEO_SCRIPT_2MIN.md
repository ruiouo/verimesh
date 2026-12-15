# VeriMesh (溯源智核) — 2 分钟路演与参赛演示视频逐秒脚本

- **适用赛事**：
  - 「智赋香江」AI 智能体应用大赛（`AC-BF-1054` · 金融与商业赛道）
  - Devpost Open Agentic Web Challenge（要求 **2 分钟以内**，建议控制在 **1 分 50 秒**）
- **演示环境**：直接录屏已部署的公网地址 `https://verimesh.onrender.com/`（提前 1 分钟先点开一次唤醒 Render 容器，确保录制全程秒响应！）
- **录制建议**：1920×1080 屏幕录制；英文旁白（可配中英双语字幕，Devpost 全球评委 + 香港评委通吃），使用 `Demo Sandbox (Zero Quota)` 保证零卡顿、零费用一次录成；也可额外剪 10 秒展示切换到 `DeepSeek` / `BYOK` 的面板。

---

## 逐秒分镜与配音台词（总时长：1:50 / 110 秒）

### Scene 1｜0:00 – 0:18（开场痛点：为什么需要 VeriMesh）
- **画面操作**：
  1. 展示浏览器打开 `https://verimesh.onrender.com/` 首页全貌，鼠标轻扫标题 `VeriMesh (溯源智核)` 与 `AC-BF-1054` 副标题。
  2. 切换显示一下右上角 `BYOK / LLM Router` 面板（展示支持 `Demo Sandbox` / `DeepSeek` / `Gemini` / `OpenAI-Compatible (SCNet.AI / Otari)`）。
- **英文配音（推荐）**：
  > "In Hong Kong cross-border finance, rules change fast—from HKMA's Stablecoins Ordinance to New CIES and Wealth Management Connect. Traditional single-LLM search quietly averages conflicting numbers into one smooth hallucination. Meet **VeriMesh**: an open, conflict-auditing multi-agent system built on FastAPI, MCP, and Open Agentic Web Profile 0.3."
- **中文对应字幕**：
  > 在香港跨境金融尽调中，监管新规高频迭代。传统单模型 AI 搜索会把互相矛盾的口径“平滑”成一段看似流畅的幻觉。这就是 **VeriMesh（溯源智核）**：基于 FastAPI、MCP 与 Open Agentic Web 规范打造的冲突核验多智能体引擎。

---

### Scene 2｜0:18 – 0:42（Open Agentic Web 开放发现与零密钥启动）
- **画面操作**：
  1. 点击右上角 `GET /agent-manifest.json ↗` 标签页（展示 `spec_version: "0.3"`, `wwaw_profile: "worldwide-agentic-web-mvp-0.3"`, `networks`, `llm_routing.user_supplied_keys_supported: true`, `peer_policy`），鼠标快速高亮 `/.well-known/agent.json` 或 `verimesh.network.json`。
  2. 切回主页面，确保 Mode 选 `Demo Sandbox (Zero Quota)`（或展示已填 BYOK），点击顶部预设按钮 **`HKMA Stablecoin Cap. 656 (EN)`**，点击 **`Verify Across Sources`**。
- **英文配音**：
  > "First, VeriMesh is an Open Agentic Website. External agents can discover our 3-node network via `/agent-manifest.json` and `verimesh.network.json` with full CORS support, while visitors bring their own LLM keys—never touching server secrets. Let's audit HKMA's Stablecoin capital, interest ban, and retail rules."
- **中文对应字幕**：
  > 首先，VeriMesh 是一个开放智能体网站：外部智能体可通过 `/agent-manifest.json` 发现我们的三节点网络与 MCP 工具，访客也可自带密钥（BYOK）。下面我们一键核验香港金管局《稳定币条例》的资本与派息红线。

---

### Scene 3｜0:42 – 1:18（三阶段 MCP 协作与冲突矩阵高潮）
- **画面操作**：
  1. 镜头聚焦中部 `1. Planner → 2. Web Researcher (MCP) → 3. Verifier & Synthesizer` 三个状态灯依次点亮，下方的 `[MCP:grade_source_authority]` 日志流实时滚动。
  2. 报告生成后，先特写顶部指标胶囊：**`Conflicts Flagged: 5` · `Sources Graded: 4` · `MCP Calls: 4`**。
  3. 向下滚动展示 **`Multi-Source Verification Matrix`** 中的 `⚠️ Conflict` 警示行（`HK$25M` vs `HK$5M`、禁止派息 vs Staking 混淆、仅限持牌发行人零售 vs 误导散户买 USDT），以及 **`Actionable Follow-up Recommendations`**。
  4. 点击正文中的一个 **`[1]`** 或 **`[4]`** 引用徽章，展示右侧 **`Source Provenance Cards`** 自动平滑滚动高亮并展示 `Tier 1 (Official/Primary)` 与 `Tier 3 (Secondary/Web)` 权威分级标签。
- **英文配音**：
  > "Watch the three-stage pipeline in real time: Planner generates orthogonal queries, Web Researcher executes MCP tools with SSRF safeguards and grades source authority from Tier 1 regulators to Tier 3 blogs, and Verifier runs adversarial cross-checking. Instead of hiding contradictions, VeriMesh flags 5 conflict signals side-by-side—catching the HK$25M vs HK$5M conflation and the statutory interest ban—and every inline citation jumps straight to its provenance card."
- **中文对应字幕**：
  > 三阶段实时协同运转：Planner 拆解正交查询，Researcher 通过 MCP 工具分级抓取并标注 Tier 1–3 权威度，Verifier 进行对抗式比对。VeriMesh 不掩盖矛盾，而是直接标出 5 处冲突信号，并且正文每个 `[1]` 引用都可一键定位右侧原文证据卡。

---

### Scene 4｜1:18 – 1:50（大湾区场景拓展、导出底稿与双赛收尾）
- **画面操作**：
  1. 快速点选 **`New CIES 房产上限与新规 (中文)`** 或 **`大湾区跨境理财通 2.0 额度核验 (中文)`** 跑 2 秒（展示中文合规场景同样精准标出 1500 万 vs 1000 万住宅子上限 / 150 万+150 万双通道拆分）。
  2. 点击报告右上角 **`Export .md`** / **`Export .json`** 下载审计底稿。
  3. 最后切回 `https://github.com/ruiouo/verimesh` 仓库页（或打出一张含 GitHub + Render URL + `AC-BF-1054` 的片尾卡片）收尾。
- **英文配音**：
  > "It seamlessly handles bilingual Hong Kong workflows like New CIES and Greater Bay Area Wealth Management Connect, exporting audit-ready Markdown and JSON briefs in one click. VeriMesh is live, open-source on GitHub, and ready for the Open Agentic Web. Thank you!"
- **中文对应字幕**：
  > 系统同时支持 New CIES、跨境理财通 2.0 等中英文尽调场景，并支持一键导出合规审计底稿。VeriMesh 已在 GitHub 开源并公网部署，期待为香港及开放智能体生态带来真正可溯源的 AI 决策基座，谢谢！
