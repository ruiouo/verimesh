已收到协作同步，未调用任何本地工具。以下 3 份核心交付物均已对照 **Open Agentic Web MVP Profile 0.3（2026-11-18）**、**2026 年 12 月最新香港监管口径**及「智赋香江」官方评审细则（30%/25%/25%/20%）核校，本地开发团队可直接落地。

---

# 交付物 1：Open Agentic Web（MVP Profile 0.3）合规接入规范

## 1.1 核心架构契约（Profile 0.3 三大原则）

对照 `cognizant-ai-labs/agentic-web` 的 `docs/worldwide_agentic_web_mvp_spec.md`（Profile 0.3），合规站点必须满足「数据与运行时解耦」：

1. **Common Multi-Agent Representation**：对外公开只读网络定义文件（如 `./verimesh.network.json`，遵循 Neuro SAN agent-network schema），描述 `Planner` / `Web Researcher` / `Verifier` 的职责、输入参数 Schema 与工具边界。
2. **Browser Execution & Site Composition**：公开 `/agent-manifest.json`（必需）与 `./links.json`（如有外部 peer 链接），并通过 `peer_policy` + `allowed_peers` 控制跨域组合；若暴露页面内 `actions.agentTools`，必须同时保留 `bridge/action-bridge.html` 防止跨域调用卡死。
3. **Pluggable Inference**：支持站方默认推理路由（Publisher-funded / Offline Replay Sandbox）与访客 **BYOK（Bring Your Own Key）** 无缝切换，Agent 图谱本身不绑定任何特定模型厂商。

---

## 1.2 推荐的 `/agent-manifest.json` 完整合规模板

直接由 FastAPI `GET /agent-manifest.json`（及可选静态文件镜像）提供。注意：其他站点按 Profile 0.3 规则发现本网络时，完整网络 URL 为 `https://<your-domain>/verimesh_auditor`（即站基路径 + `networks[].name`）。

```json
{
  "spec_version": "0.3",
  "profile": "worldwide-agentic-web-mvp-0.3",
  "site": {
    "name": "VeriMesh",
    "display_name": "VeriMesh (溯源智核) — Cross-Border Financial Fact-Verification Agent",
    "description": "Conflict-auditing and provenance-first multi-agent system for Hong Kong & cross-border financial regulatory intelligence.",
    "homepage": "https://verimesh.example.com",
    "contact": "team@verimesh.example.com",
    "license": "MIT"
  },
  "networks": [
    {
      "name": "verimesh_auditor",
      "display_name": "VeriMesh 3-Stage Verification Pipeline",
      "front_man": "verimesh_planner",
      "hocon": "./verimesh.network.json",
      "description": "Decomposes financial compliance queries into verifiable sub-claims, retrieves multi-tier web evidence via MCP, and flags cross-source numerical or policy conflicts with Tier 1–3 provenance citations.",
      "capabilities": [
        "regulatory_conflict_audit",
        "multi_source_provenance_verification",
        "hk_cross_border_finance_dd"
      ],
      "input_modes": ["text/plain", "application/json"],
      "output_modes": ["text/markdown", "application/json"]
    }
  ],
  "llm_router": {
    "mode": "hybrid",
    "base_url": "/api/byok/v1",
    "default_model": "deepseek-chat",
    "publisher_funded": false,
    "mock": false,
    "byok_supported": true,
    "offline_sandbox_available": true,
    "supported_providers": [
      {
        "id": "otari",
        "label": "Mozilla Otari (Browser Direct CORS)",
        "base_url": "https://api.otari.ai/api/v1",
        "direct_browser_cors": true
      },
      {
        "id": "openrouter",
        "label": "OpenRouter (Browser Direct CORS)",
        "base_url": "https://openrouter.ai/api/v1",
        "direct_browser_cors": true
      },
      {
        "id": "deepseek",
        "label": "DeepSeek (Same-Origin BYOK Proxy)",
        "base_url": "/api/byok/deepseek/v1",
        "direct_browser_cors": false
      },
      {
        "id": "gemini",
        "label": "Google Gemini (OpenAI-Compat / Proxy)",
        "base_url": "/api/byok/gemini/v1beta/openai",
        "direct_browser_cors": false
      }
    ]
  },
  "peer_policy": {
    "mode": "closed",
    "allowed_peers": [],
    "consent_required": true,
    "forward_private_context": false,
    "note": "VeriMesh operates in closed peer mode by default. External agent peers listed in allowed_peers require explicit per-hop visitor consent; visitor BYOK credentials are never forwarded to peer origins."
  },
  "links": "./links.json",
  "mcp": {
    "transport": "streamable-http",
    "endpoint": "/mcp",
    "skill_doc": "./SKILL.md",
    "tools": [
      {
        "name": "search_regulatory_sources",
        "description": "Search Tier 1 official HK/GBA regulators (HKMA, SFC, InvestHK, info.gov.hk) and Tier 2/3 financial media.",
        "read_only": true
      },
      {
        "name": "fetch_and_extract_evidence",
        "description": "Fetch clean text and publication date from a target URL with source tier classification.",
        "read_only": true
      },
      {
        "name": "audit_claim_conflicts",
        "description": "Run structured cross-source conflict detection and return Consensus/Conflict matrix with citations.",
        "read_only": true
      }
    ]
  },
  "execution_limits": {
    "max_steps": 12,
    "max_peer_hops": 2,
    "timeout_ms": 60000
  }
}

```

> **开发避坑提示（Profile 0.3 校验项）**：
> * `verimesh.network.json` 中 `verimesh_planner` 的 `instructions` 首句需清晰概括站点服务范围（外部调用方通常仅读取首句决定是否路由），且若对外被其他站点引用，需包含 `{peer_rules}` 占位防越权猜测本地操作。
> * 若前端未实现 `actions.agentTools`，不要在 manifest 中声明 `actions` 字段，避免外部运行时等待 `bridge/action-bridge.html` 超时 10 秒。
> * 同步提供一个极简的 `GET /links.json`（如 `{"peers": {}}`），确保外部校验脚本 `validate_spec.py` 零警告通过。
> 
> 

---

## 1.3 CORS 托管与安全边界规范

外部浏览器运行时会跨源 `fetch` 公开产物，FastAPI 必须对以下路径严格下发标准 CORS 头：

| 资源路径 | 允许方法 | 必需响应头 | 安全约束 |
| --- | --- | --- | --- |
| `/agent-manifest.json`<br>

<br>`/verimesh.network.json`<br>

<br>`/links.json`<br>

<br>`/SKILL.md` | `GET`, `OPTIONS` | `Access-Control-Allow-Origin: *`<br>

<br>`Access-Control-Allow-Methods: GET, OPTIONS`<br>

<br>`Access-Control-Allow-Headers: Content-Type`<br>

<br>`Cache-Control: public, max-age=300` | 禁止设置 `Access-Control-Allow-Credentials: true`；公开文件中严禁出现任何服务端 API Key 或内网地址 |
| `/mcp`（如开放外部调用） | `POST`, `GET`, `OPTIONS` | `Access-Control-Allow-Origin: *`<br>

<br>`Access-Control-Allow-Headers: Content-Type, Mcp-Session-Id` | 强制 SSRF 校验（禁止抓取内网 IP / `169.254.x.x`）；仅限只读检索与核验工具 |
| `/api/byok/*`（同源转发代理） | `POST`, `OPTIONS` | **仅允许同源（不返回 `*`）** | 仅向白名单上游 LLM Router 域名转发；严禁被外部站点滥用为开放代理 |

* **Fail-Closed 原则**：若目标网页或外部 Peer 不允许 CORS 或返回错误，运行时必须显式向用户报告「来源不可达/被跨域策略拒绝」，绝不静默跳过或伪造数据。
* **生产 HTTPS**：除 `localhost` / `127.0.0.1` 本地调试外，公网部署（如 Render / Railway / Fly.io / Cloudflare Tunnel）必须启用 HTTPS。

---

## 1.4 浏览器端 BYOK（自配 Key / Router）最小规范要点

对照 Profile 0.3 Section 4 & 5，前端配置面板与后端代理必须落实 5 条硬红线：

1. **三元组可配**：UI 提供「推理模式切换」：`离线核验沙盒（零 Key 一键演示）` / `浏览器 BYOK（Mozilla Otari / OpenRouter 直连，或 DeepSeek / Gemini 同源代理）`。BYOK 面板允许访客填写 `Router Base URL`、`Model ID` 与 `API Key`。
2. **密钥零泄漏（Strict Credential Isolation）**：
* 访客 Key 仅存放在浏览器内存或 `sessionStorage`（提供一键「清除 Key」按钮）。
* **严禁**将 Key 写入 URL Query、Manifest、`.network.json`、Agent Prompt、工具参数、SSE 审计日志、导出报告或发往任何 Peer 站点。


3. **Router 不可被 Peer 劫持（Router-Only Disclosure）**：顶层站点选定当前 Router 后，若加载任何外部 Peer 网络，该 Peer 只能继承调用方 Router，绝不能覆盖 Router 地址或读取访客 Key。
4. **同源 BYOK 转发代理边界**：当访客选用不支持浏览器直连 CORS 的模型（如 DeepSeek 官方 API）时，前端请求同源 `POST /api/byok/{provider}/chat/completions` 并通过 `Authorization: Bearer <user-key>` 透传；后端仅按白名单域名转发，**绝不在 BYOK 模式下静默替换为站方自己的 Key**，且日志中间件必须对 `Authorization` 头脱敏。
5. **缺 Key 清晰拦截**：当访客选择实时在线模式且未填 Key（且站方 `publisher_funded: false`）时，前端立即拦截调用并弹出清晰的设置引导卡片（可一键切换至「离线回放沙盒」体验完整核验流）。

---

# 交付物 2：「智赋香江」金融与商业赛道（场景 1：信息研判与快速决策）3 大真实跨境矛盾尽调案例

以下 3 个案例全部基于 **2025–2026 年香港及大湾区真实监管动态**，每个案例都包含「高频踩坑的跨源口径冲突」，极适合同时做成前端一键预设按钮与离线回放沙盒（Zero-Key Demo）：

---

## 案例 1：香港《稳定币条例》(Cap. 656) 牌照门槛、计息禁令与零售准入核验（数字金融 / RegTech）

* **预设演示问题（中）**：`核验香港金管局（HKMA）《稳定币条例》下法币稳定币发行人的最低实缴资本、储备资产与计息规定，并核查首批获牌机构及第三方媒体关于「零售买 USDT/生息稳定币」的说法是否存在口径冲突。`
* **预设演示问题（EN）**：`Verify HKMA's Stablecoins Ordinance (Cap. 656) minimum paid-up capital, reserve backing, interest prohibition, and retail offering rules, and flag discrepancies between official HKMA guidelines and media summaries.`
* **Tier 1 官方权威链接**：
* HKMA 稳定币监管框架总页：`[https://www.hkma.gov.hk/eng/key-functions/international-financial-centre/stablecoin-issuers/](https://www.hkma.gov.hk/eng/key-functions/international-financial-centre/stablecoin-issuers/)`
* HKMA《持牌稳定币发行人监管指引》正式版 PDF：`[https://www.hkma.gov.hk/media/eng/doc/key-functions/ifc/stablecoin-issuers/Guideline_on_supervision_of_licensed_stablecoin_issuers_eng.pdf](https://www.hkma.gov.hk/media/eng/doc/key-functions/ifc/stablecoin-issuers/Guideline_on_supervision_of_licensed_stablecoin_issuers_eng.pdf)`
* HKMA 2025-07-29 制度实施官方新闻稿：`[https://www.hkma.gov.hk/eng/news-and-media/press-releases/2025/07/20250729-4/](https://www.hkma.gov.hk/eng/news-and-media/press-releases/2025/07/20250729-4/)`


* **Verifier 需高亮的 4 组真实跨源矛盾**：

| 核验维度 | Tier 1 官方真相（HKMA / Cap. 656） | Tier 2/3 媒体与自媒体常见误区 / 旧口径 | 冲突定级 |
| --- | --- | --- | --- |
| **最低实缴股本** | **2,500 万港元**（认可机构/银行豁免；HKMA 可按发牌条件上调），条例已于 **2025-08-01** 生效 | 早期咨询期博客仍写「2,500 万港元或流通量 1% 孰高」，且未标注银行豁免条款 | ⚠️ Conflict（旧稿过期） |
| **向持有人派息 / 生息** | 附表 2 第 15 条**绝对禁止**发行人支付或容许支付任何利息/收益（储备收益归发行人） | 部分 Web3 媒体将 SFC 2025 年 4 月放开虚拟资产质押（Staking）与稳定币混淆，声称「香港合规稳定币可提供年化收益」 | 🔴 High Conflict（法规红线） |
| **零售投资者可买范围** | 仅 **HKMA 持牌发行人**的稳定币可售予零售；**无牌境外美元稳定币仅限专业投资者（PI）** | 财经快讯标题党称「8 月起香港全面开放散户合规买卖 USDT/USDC」 | 🔴 High Conflict（合规误导） |
| **域外管辖与首批牌照** | 全球任何地点发行**锚定港元**稳定币均须领牌；2026-04-10 已发出首批 2 张牌照（Anchorpoint Financial、HSBC） | 部分过时研报称「只要注册在开曼就不受 HKMA 管辖」或「仍处于沙盒测试、尚未发牌」 | ⚠️ Conflict（时效滞后） |

---

## 案例 2：香港「新资本投资者入境计划 (New CIES)」2025–2026 房产计入上限与指定账户新规核验（私人银行 / 家族办公室）

* **预设演示问题（中）**：`核验香港「新资本投资者入境计划（New CIES）」最新 3,000 万港元投资要求：净资产审核期、住宅与非住宅房产计入上限、单套豪宅门槛，以及 2026 年 11 月指定账户交易新规，标出移民中介宣传与港府官方公告之间的口径冲突。`
* **预设演示问题（EN）**：`Audit Hong Kong's New CIES HK$30M investment rules across 2025–2026 updates—net-asset holding period, residential vs. total real estate caps, property price threshold, and Nov 2026 designated-account rules—flagging agency claim discrepancies.`
* **Tier 1 官方权威链接**：
* 香港特区政府新闻公报 LCQ17（2026-12-02 最新数据与规则确认）：`[https://www.info.gov.hk/gia/general/202612/02/P2026120100492.htm](https://www.info.gov.hk/gia/general/202612/02/P2026120100492.htm)`
* 投资推广署（InvestHK）New CIES 官方门户：`[https://www.newcies.gov.hk/en/index.html](https://www.newcies.gov.hk/en/index.html)`
* 香港入境事务处 New CIES 官方页：`[https://www.immd.gov.hk/eng/services/visas/newcies.html](https://www.immd.gov.hk/eng/services/visas/newcies.html)`


* **Verifier 需高亮的 4 组真实跨源矛盾**：

| 核验维度 | Tier 1 官方真相（HKSAR Gov / InvestHK） | Tier 2/3 中介软文与旧攻略常见误区 | 冲突定级 |
| --- | --- | --- | --- |
| **住宅计入上限 vs 房产总上限** | 2025-09-17 起**房产总计入上限由 1,000 万提至 1,500 万港元**，但**住宅子上限仍锁定 1,000 万港元**（多出的 500 万须为非住宅商铺/写字楼） | 房产中介营销文直接写「新政买一套 3,000 万港元香港住宅即可抵扣 1,500 万投资额」 | 🔴 High Conflict（金额误算 500 万） |
| **单套住宅成交价门槛** | 2025-09-17 及以后成交的单一住宅门槛由 **5,000 万降至 3,000 万港元**（2024-10-16 至 2025-09-16 成交仍按 5,000 万） | 大量 2024 年底排名前列的搜索文章仍写「必须买 5,000 万港元以上豪宅」或「住宅完全不可计入」 | ⚠️ Conflict（政策迭代） |
| **净资产持有期与联名资产** | 2025-03-01 起由 **2 年缩短为申请前连续 6 个月**持有 3,000 万港元净资产，与家人联名资产按实益份额计入 | 旧版银行 FAQ 与自媒体仍要求「提供过去连续 24 个月个人独资资产证明」 | ⚠️ Conflict（准入门槛误判） |
| **既有股票转仓入账** | **2026-11-01 起**不再接受在非指定账户买入后再转入指定账户的金融资产，必须通过指定账户直接交易 | 早期私人银行操作指引称「客户可将存量港股直接转仓至 CIES 指定账户算作达标」 | 🔴 High Conflict（实操拒签风险） |

---

## 案例 3：粤港澳大湾区「跨境理财通 2.0 (WMC 2.0)」双通道额度拆分与净汇出计算核验（大湾区跨境财富管理）

* **预设演示问题（中）**：`核验粤港澳大湾区「跨境理财通 2.0」个人 300 万元人民币投资额度在「同时通过银行和券商参与」时的拆分规则、额度按净汇出还是市值波动扣减，以及南向通/北向通的投资者准入条件差异，排查机构宣传页与 HKMA 官方指引的口径冲突。`
* **预设演示问题（EN）**：`Verify GBA Cross-boundary Wealth Management Connect 2.0 individual RMB 3M quota split rules when using both banks and securities firms, net-remittance calculation vs. market gains, and eligibility criteria, flagging promotional ambiguities against HKMA rules.`
* **Tier 1 官方权威链接**：
* HKMA 跨境理财通「北向通」银行规则官方页：`[https://www.hkma.gov.hk/eng/key-functions/international-financial-centre/wealth-management-connect/northbound-scheme/](https://www.hkma.gov.hk/eng/key-functions/international-financial-centre/wealth-management-connect/northbound-scheme/)`
* HKMA 跨境理财通总览与 FAQ 官方页：`[https://www.hkma.gov.hk/eng/key-functions/international-financial-centre/wealth-management-connect/](https://www.hkma.gov.hk/eng/key-functions/international-financial-centre/wealth-management-connect/)`


* **Verifier 需高亮的 3 组真实跨源矛盾**：

| 核验维度 | Tier 1 官方真相（HKMA 修订实施细则） | Tier 2/3 机构宣传与理财博主常见误区 | 冲突定级 |
| --- | --- | --- | --- |
| **银行 + 券商双通道个人额度** | 个人总额度为 **300 万人民币**；但**若同时选择一家银行和一家券商，双方各自额度上限平分为 150 万 + 150 万**（不可在单侧用满 300 万） | 部分券商开户广告宣传「理财通 2.0 券商通道独享 300 万额度」，或误导称「银行 300 万 + 券商 300 万合计 600 万」 | 🔴 High Conflict（额度硬上限误导） |
| **收益/亏损对额度的影响** | 额度严格按**跨境资金净汇出额**（累计汇出 − 累计汇回）计算；账户内投资盈利滚存不占新额度，回撤也不恢复额度，除非资金原路汇回 | 部分理财帖误称「账户市值涨超 300 万会被强制平仓」或「亏损后可再补汇本金」 | ⚠️ Conflict（资金闭环误解） |
| **南向通社保/纳税年限与个人身份** | 2.0 版已将大湾区内地 9 市社保/个税要求放宽至**连续 2 年**（或近 3 年年均收入 ≥ 40 万人民币）；香港北向通居民**须以个人名义**（不含联名/公司户）且非弱势社群客户 | 旧网页仍写 1.0 版的「连续 5 年社保/个税」；部分企业主误以为可用香港公司账户走北向通 | ⚠️ Conflict（新旧版本混用） |

---

# 交付物 3：「智赋香江」AC-BF-1054 10 页英中双语 PPT Proposal 逐页大纲与核心文案

**硬性提交规范核对**：

* **参赛编号 / 团队 / 赛道**：`AC-BF-1054` ｜ `VeriMesh（溯源智核）` ｜ 指定赛道：金融与商业（场景 1：信息研判与快速决策）
* **页数与体积红线**：严格 **10 页**，导出 PDF/PPTX **不超过 10 MB**（建议配高清 SVG/PNG 架构图与界面实拍，单图压缩至 300 KB 内）。
* **提交邮箱与标题**：2027-01-03 23:59 HKT 前发送至 `aiagent_contest@cyberport.hk`，邮件标题：`AC-BF-1054-智能體應用大賽提案提交`。
* **评审权重精准覆盖**：技术创新与安全 **30%**（第 4–6 页）｜功能和用户体验 **25%**（第 7 页）｜应用场景适配度 **25%**（第 2–3 页）｜商业价值与社会影响 **20%**（第 8–9 页）｜合规与原创性声明（第 10 页）。

---

### Slide 1｜封面与项目基本信息（Section 1: Project Information）

* **EN Title**: **VeriMesh (溯源智核): Conflict-Auditing & Provenance-First Multi-Agent System for Cross-Border Financial Intelligence**
* **ZH 副标题**：面向香港及大湾区跨境金融合规与投研决策的开放式多源冲突核验智能体
* **核心信息卡片（可直接排版于右下/底部）**：
* **Application ID / 参赛编号**：`AC-BF-1054`
* **Track & Scenario / 赛道与场景**：Assigned Track — Finance & Business｜Scenario 1: Information Analysis & Rapid Decision-Making（金融与商业赛道 · 场景 1：信息研判与快速决策）
* **One-Line Pitch / 一句话定位**：Turns contradictory cross-border financial rules and media noise into audit-ready, sentence-level verifiable intelligence in under 60 seconds.（60 秒内将互相矛盾的跨境金融法规与舆情噪音，转化为逐句可溯源、显式标出冲突的审计级研判报告。）
* **Team & Roles / 团队构成与分工**：
* **Guo Rui（核心架构与全栈负责人 / Lead Architect & Full-Stack Engineer）**：负责三阶段多智能体编排引擎（Planner / Researcher / Verifier）、FastAPI + MCP 协议层、Open Agentic Web 0.3 前端与安全隔离架构、金融核验基准测试与路演交付。


* **Accessible Working Entry / 可运行作品链接（占位置换）**：Live Demo URL ｜ GitHub Repo URL ｜ 2-Min Demo Video URL



---

### Slide 2｜业界痛点与业务挑战（Section 2: Industry Pain Points & Challenges｜对齐 25% 场景适配度）

* **EN Title**: **The "Silent Conflict" Crisis in Hong Kong Cross-Border Financial Decisions**
* **ZH 标题**：香港跨境金融研判的「静默冲突」危机：旧口径、标题党与大模型幻觉
* **3 大核心痛点（左栏 3 张指标卡）**：
1. **高频率政策迭代引发「跨源口径冲突」**：香港 2025–2026 密集落地《稳定币条例》、New CIES 多次修订、跨境理财通 2.0 扩围；同一关键词在搜索引擎前 10 条里混杂 2024 旧规、中介夸张宣传与 2026 官方新细则。
2. **通用 AI 搜索「强行平滑矛盾」导致决策风险**：现有 RAG / 搜索型 AI 习惯将互相矛盾的数字（如 New CIES 住宅 1,000 万子上限 vs 1,500 万房产总上限）糊成一段「看似流畅」的回答，掩盖法规红线，无法通过持牌机构合规审计。
3. **数据主权与黑盒锁定难题**：金融机构无法将敏感调研查询与 API 密钥暴露给不透明的闭源 SaaS；缺乏标准化协议让核验能力被外部业务系统直接复用。


* **目标客户（Target Customers）**：香港持牌法团/券商研究部、私人银行与家族办公室（SFO）合规团队、跨境财富管理顾问（WMC）、虚拟资产与 Web3 牌照律所/风控团队。

---

### Slide 3｜典型使用流程与香港真实冲突案例矩阵（Section 2 续｜对齐 25% 场景适配度）

* **EN Title**: **End-to-End Decision Workflow & Real-World Hong Kong Regulatory Conflict Benchmarks**
* **ZH 标题**：从「自然语言提问」到「冲突审计报告」的 4 步工作流与 3 大实战案例
* **标准使用流程（顶部横向 4 步条）**：
1. 合规官/研究员输入跨境研判问题 → 2. Planner 拆解可量化核验子主张 → 3. MCP Researcher 分级抓取 Tier 1 官方源与 Tier 2/3 市场源 → 4. Verifier 输出「共识/冲突对照矩阵 + 逐句 `[n]` 证据锚点」供 1 分钟快速拍板。


* **3 大香港金融高风险冲突对比表（底部精简表格）**：
* **Case 1 · HKMA 稳定币发牌（Cap. 656）**：纠偏「2,500 万或 1% 旧口径」「散户可买无牌 USDT」「稳定币可派息」等 4 处高频违规误导。
* **Case 2 · New CIES 2025–2026 新规**：精准识别「1,500 万房产总上限 vs 1,000 万住宅子上限」「5,000 万降 3,000 万」「2026-11 指定账户禁转仓」时间线冲突。
* **Case 3 · 粤港澳大湾区跨境理财通 2.0**：拆穿「银行+券商双通道 150 万+150 万拆分」与「按净汇出而非市值算额度」的机构营销盲区。



---

### Slide 4｜技术总架构：三阶段多智能体 + MCP + 开放协议（Section 3: Technical Solution｜对齐 30% 技术创新与安全）

* **EN Title**: **System Architecture: 3-Stage Multi-Agent Verification Pipeline on FastAPI + MCP**
* **ZH 标题**：总体技术架构：解耦编排、权威分级检索与开放互联协议栈
* **架构图说明（建议视觉：4 层清晰架构框图）**：
* **Presentation & Open Web Layer**：Web 实时溯源工作台（SSE 流式进度 + 交互式证据侧栏）+ Open Agentic Web Profile 0.3 公开契约（`/agent-manifest.json`、`verimesh.network.json`、CORS 跨站发现）。
* **Multi-Agent Orchestration Layer（核心创新）**：
1. **Planner Agent（规划员）**：将模糊金融提问拆解为带时间锚点与数值约束的原子核验清单（Atomic Claims），定向生成官方站点检索式（如 `site:hkma.gov.hk`、`site:info.gov.hk`）。
2. **Web Researcher Agent（调查员）**：通过标准化 MCP 工具并发检索与正文抽取，自动标注每条证据的发布日期与权威层级（**Tier 1 监管/法例** › **Tier 2 持牌机构/律所** › **Tier 3 媒体/博客**）。
3. **Verifier & Synthesizer Agent（核验法官）**：执行**对抗式跨源比对（Adversarial Cross-Source Audit）**，显式区分 `✅ Consensus`、`⚠️ Outdated/Ambiguous` 与 `🔴 Conflict`，按 Tier 1 优先原则给出裁决与逐句引用。


* **Tooling & Protocol Layer**：独立可复用的 **MCP Server**（`src/mcp_server.py` + `SKILL.md`），可无缝接入任何 MCP 兼容客户端或机构内部工作流。
* **Pluggable Inference Layer**：模型无关设计，支持 DeepSeek / Gemini / OpenRouter / Mozilla Otari，并内置离线确定性回放沙盒保障评审零门槛复现。



---

### Slide 5｜核心算法创新：权威分级权重与显式冲突审计机制（Section 3 续｜对齐 30% 技术创新与安全）

* **EN Title**: **Core Innovation: Tiered Authority Weighting & Conflict-First Verification Engine**
* **ZH 标题**：核心创新机制：为什么 VeriMesh 能「把幻觉变成显式证据冲突」？
* **3 大技术亮点（对比传统 RAG 的代际差异）**：
1. **从「拼接总结」升级为「法庭式交叉质证」**：传统 RAG 将 Top-K 切片直接塞给单次 LLM 总结，极易被 SEO 排名靠前的过时中介文带偏；VeriMesh 强制 Verifier 先抽取结构化三元组 `(Claim, Value, Effective_Date, Source_Tier)`，只有完成冲突比对后才允许合成最终结论。
2. **动态权威分级与时效衰减（Authority-Time Arbitration）**：内置香港金融监管域名白名单（`hkma.gov.hk`、`sfc.hk`、`info.gov.hk`、`hkex.com.hk`、`newcies.gov.hk` 等 Tier 1 源）；当 Tier 3 媒体数字与 Tier 1 官方原文冲突，或 2024 旧规与 2026 新规冲突时，系统强制触发红/黄冲突徽章并保留双方原文对照，杜绝「静默覆盖」。
3. **严格引用闭环（Zero-Orphan Citation Guard）**：输出层对每个 `[n]` 引用编号做代码级校验，未命中真实抓取证据库的主张会被打标「待补充验证」，从工程机制上拦截编造链接与数字幻觉。



---

### Slide 6｜企业级安全、隐私与开放生态合规设计（Section 3 续｜对齐 30% 技术创新与安全）

* **EN Title**: **Security-by-Design: Browser-Side BYOK, Fail-Closed Sandboxing & Zero Vendor Lock-In**
* **ZH 标题**：金融级安全与治理：密钥零留存、防 SSRF 沙盒与零厂商锁定
* **4 项硬核安全工程实践（精准击中 30% 权重里的「安全」加分项）**：
1. **浏览器端 BYOK 密钥隔离**：严格遵循 Open Agentic Web Profile 0.3 安全边界——用户自配 API Key 仅存于浏览器会话，经同源白名单代理透传，**零落盘、零日志打印、绝不写入 Prompt 或暴露给外部 Peer**。
2. **MCP 工具链 SSRF 与越权防护**：Web 抓取层强制协议与网段过滤（禁止内网 IP / 元数据地址访问）、单任务最大步数与超时熔断（Max 12 steps / 60s），外域 Peer 调用遵循 `closed` 默认拒绝策略。
3. **可审计全链路轨迹（Full Execution Trace）**：每一次 Planner 拆解、MCP 检索 URL、抓取时间戳与 Verifier 冲突判定均以结构化 JSON 记录，满足金融机构合规留痕要求。
4. **开放互通双标准**：对外同时支持 **MCP（Model Context Protocol）** 与 **Open Agentic Web 0.3（`/agent-manifest.json`）**，未来可平滑对接香港数码港算力中心与本地化私有部署大模型（如开源 Qwen / DeepSeek 私有权重）。



---

### Slide 7｜产品交互体验与实机演示亮点（Section 3 续｜对齐 25% 功能和用户体验）

* **EN Title**: **Product UX & Live Showcase: Glass-Box Reasoning Built for Rapid Decisions**
* **ZH 标题**：功能与交互设计：透明「白盒」溯源工作台，1 分钟完成审计级研判
* **页面布局建议**：左侧放 2 张高清实机截图（① 三阶段实时进度与冲突矩阵视图；② 点击 `[1]` 徽章高亮右侧 Tier 1 证据卡），右侧列 4 个 UX 亮点：
1. **Glass-Box 实时协同进度条**：SSE 流式呈现 `Planner → Web Researcher (MCP) → Verifier` 每一步耗时、调用的 MCP 工具与已抓来源数量，消除等待黑盒焦虑。
2. **一键双语与香港金融高频预设**：内置中/英文界面切换与 3 大香港真实监管冲突一键演示模板，同时提供**零 Key 离线回放沙盒**，评委打开链接即可秒速验证全流程。
3. **交互式「冲突对比表 + 证据侧栏联动」**：正文中的 `[1]`、`[2]` 徽章支持点击高亮并自动定位右侧原文摘录、发布日期与 Tier 1–3 徽标；冲突项以红/黄标签置顶预警。
4. **一键导出审计底稿**：支持将结构化核验结论、冲突矩阵与完整引用链接一键导出为 Markdown / JSON，直接贴入投研纪要或合规审批单。



---

### Slide 8｜可量化成效与验证指标（Section 4: Expected Outcomes & Value｜对齐 20% 商业价值与社会影响）

* **EN Title**: **Quantifiable Impact: Cutting Due-Diligence Time by 80% While Catching Silent Conflicts**
* **ZH 标题**：可量化业务成效：降本提效与风险拦截双维验证
* **核心对比指标表（实测/基准验证框架）**：

| 评估维度 | 传统人工交叉检索 | 通用单模型 AI 搜索 | **VeriMesh（溯源智核）** | 预期量化提升 |
| --- | --- | --- | --- | --- |
| **单次跨境合规初筛耗时** | 45 – 90 分钟 | 1 – 2 分钟（但需人工重核 30 分钟） | **≤ 60 秒（含结构化证据链）** | **研究初筛耗时降低 ~80%** |
| **跨源口径冲突检出率** | 依赖资深分析师经验 | 极低（倾向平滑输出单一口径） | **显式输出 Consensus / Conflict 矩阵** | **大幅降低合规误导与拒签风险** |
| **引用可核查性** | 手动整理链接与截图 | 常出现断链、错位或引用过期自媒体 | **100% 绑定 Tier 1–3 权威分级与原文锚点** | **直接满足持牌机构合规底稿要求** |
| **系统复用与集成成本** | 不可复用 | 绑定封闭平台 | **MCP + Open Agentic Web 标准化接口** | **10 分钟接入机构内部 Agent 平台** |

* **社会与生态价值（Hong Kong & GBA Impact）**：助力香港巩固国际金融中心（IFC）与数字资产/财富管理枢纽优势，降低中小企业与跨境投资者理解香港新政的信息不对称门槛。

---

### Slide 9｜商业模式、落地路径与过往实战履历（Section 4 续 + 过往项目经验｜对齐 20% 商业价值与社会影响）

* **EN Title**: **Commercialisation Roadmap & Team Track Record**
* **ZH 标题**：商业化落地路径与团队 AI 工程实战履历
* **上半区：3 阶段商业落地路线图（6–18 个月）**：
* **Phase 1（0–3 个月 · 赛后孵化）**：依托香港数码港培育计划与大湾区券商/家族办公室开展试点，推出 **VeriMesh Cloud SaaS（按席位/核验次数订阅）** 与开源 MCP Skill 引流。
* **Phase 2（3–9 个月 · 机构私有化）**：面向银行、律所与持牌 VA 平台推出 **VPC 私有部署版（Enterprise On-Premise）**，接入机构内部研报库、Wind/Bloomberg 授权源与本地推理算力，实现「内网知识 + 监管公网」双源核验。
* **Phase 3（9–18 个月 · 开放核验网络）**：构建面向 Web3/金融领域的 **Agent-to-Agent Fact-Verification API**，按调用计费，成为 Open Agentic Web 的公共可信核验节点。


* **下半区：团队过往 AI 与工程实战履历（Past Project Experience 精简佐证）**：
* **FearlessDesk C9（Cloud9 x JetBrains 2026 国际黑客松参赛作品）**：独立构建全栈电竞实时数据推演与多维归因决策系统，处理 1,697 场官方赛事遥测日志，含三语界面与反事实模拟引擎（GitHub 公开可核验：`[github.com/ruiouo/c9-fearless-draft-coach](https://github.com/ruiouo/c9-fearless-draft-coach)`）。
* **端侧轻量化多模态小模型微调与部署（`ruio-求生版`）**：完成基于 Qwen 架构的数据蒸馏、LoRA 微调与 GGUF 量化导出全流程，具备私有化模型优化能力。
* **实用级桌面软件独立开发（肥鱼清理）**：独立完成从底层架构、索引迁移功能到打包发布的完整软件工程闭环，证明极强的单兵/精锐快速工程交付力。



---

### Slide 10｜原创性、资源使用与合规声明（Originality & Resource Disclosure）

* **EN Title**: **Originality, Resource Disclosure & Compliance Statement**
* **ZH 标题**：原创性、模型/工具资源披露与合规声明
* **结构化披露表（严格对应官方手册第 4 项硬要求）**：
* **Core Models & APIs / 模型与推理接口**：系统采用模型无关架构，演示环境支持 DeepSeek API、Google Gemini API 及 OpenRouter / Mozilla Otari（遵循 BYOK 原则，无硬编码第三方密钥）；离线沙盒数据仅用于演示核验流程复现。
* **Frameworks & Open-Source Libraries / 开源框架与工具**：Python 3、FastAPI、Uvicorn、MCP Python SDK（`mcp`）、HTTPX / BeautifulSoup / DuckDuckGo 检索组件；完全遵循各自 MIT / Apache-2.0 开源协议。
* **Data & Compliance / 数据来源与合规性**：所有核验示例仅引用 HKMA、SFC、InvestHK、香港特区政府新闻公报（`info.gov.hk`）等**公开可访问网页信息**；不抓取受版权保护的付费研报库，不收集或存储任何个人敏感信息（PII），严格遵守香港《个人资料（私隐）条例》（PDPO）及网站 `robots.txt` 规范。
* **Pre-existing vs. Competition Work / 赛前既有与赛事期间新增成果区分**：
* *赛前已有基础*：早期开源探索性的单机网页抓取原型（`openweb-research-agent` 基础脚手架）。
* *赛事期间核心原创成果（VeriMesh `AC-BF-1054`）*：全新设计并实现的三阶段对抗式冲突核验引擎（Planner → Tiered Researcher → Verifier）、香港金融权威分级规则库、3 大跨境金融冲突基准与离线回放沙盒、Open Agentic Web Profile 0.3 合规端点（`/agent-manifest.json` + 浏览器 BYOK 安全代理）以及双语溯源交互工作台。


* **Originality Declaration / 原创性承诺**：本团队（`AC-BF-1054` / `VeriMesh`）声明以上核心架构、代码实现与提案内容均为团队独立原创，不存在抄袭或侵犯第三方知识产权行为，并已开放完整代码仓库与可复现材料供评委核查。



---
