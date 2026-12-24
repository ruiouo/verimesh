"""Curated Hong Kong & Cross-Border Financial Conflict Demo Scenarios (Zero-Quota Replay)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DemoScenario:
    id: str
    label: str
    topic: str
    intent_summary: str
    queries: list[dict[str, str]]
    sources: list[dict[str, Any]]
    report_markdown: str


DEMO_SCENARIOS: list[DemoScenario] = [
    DemoScenario(
        id="hkma_stablecoin_en",
        label="HKMA Stablecoin Cap. 656 (EN)",
        topic=(
            "Verify HKMA's Stablecoins Ordinance (Cap. 656) minimum paid-up capital, "
            "reserve backing, interest prohibition, and retail offering rules, and flag "
            "discrepancies between official HKMA guidelines and media summaries."
        ),
        intent_summary=(
            "Audit HKMA Cap. 656 fiat-referenced stablecoin (FRS) issuer capital, "
            "interest ban, and retail licensing restrictions across official vs. media sources."
        ),
        queries=[
            {
                "id": "Q1",
                "angle": "Primary/Official",
                "query": "site:hkma.gov.hk Stablecoins Ordinance Cap. 656 minimum paid-up capital HK$25M",
            },
            {
                "id": "Q2",
                "angle": "Quantitative/Latest",
                "query": "HKMA licensed stablecoin issuer interest prohibition retail offering rules",
            },
            {
                "id": "Q3",
                "angle": "Counter-Evidence/Nuance",
                "query": "Hong Kong stablecoin yield staking USDT retail misconception discrepancy",
            },
        ],
        sources=[
            {
                "id": 1,
                "title": "HKMA — Stablecoin Issuers Regulatory Regime (Cap. 656)",
                "url": "https://www.hkma.gov.hk/eng/key-functions/international-financial-centre/stablecoin-issuers/",
                "tier": "Tier 1 (Official/Primary)",
                "excerpt": (
                    "Under the Stablecoins Ordinance (Cap. 656), a licensed FRS issuer must maintain "
                    "minimum paid-up share capital of HK$25 million (with Authorized Institution exemptions), "
                    "100% high-quality liquid reserve backing, and may not pay interest to stablecoin holders."
                ),
            },
            {
                "id": 2,
                "title": "HKMA Press Release — Implementation of Stablecoin Issuers Regulatory Regime",
                "url": "https://www.hkma.gov.hk/eng/news-and-media/press-releases/2025/07/20250729-4/",
                "tier": "Tier 1 (Official/Primary)",
                "excerpt": (
                    "Only fiat-referenced stablecoins issued by HKMA-licensed issuers may be offered to "
                    "retail investors in Hong Kong; unlicensed offshore stablecoins are restricted to professional investors."
                ),
            },
            {
                "id": 3,
                "title": "SFC — Virtual Asset Trading Platform (VATP) Guidelines",
                "url": "https://www.sfc.hk/en/Rules-and-standards/Virtual-assets",
                "tier": "Tier 1 (Official/Primary)",
                "excerpt": (
                    "SFC VATP licensing requires HK$5 million minimum paid-up capital for trading platforms "
                    "and covers staking services separately from HKMA's FRS issuer interest prohibition."
                ),
            },
            {
                "id": 4,
                "title": "Secondary Web3 Media Digest — 'HK Opens Retail Stablecoins & Yield'",
                "url": "https://example-fintech-digest.invalid/hk-stablecoin-yield-myth",
                "tier": "Tier 3 (Secondary/Web)",
                "excerpt": (
                    "Claims 'Hong Kong stablecoins require only HK$5M capital, allow direct yield/interest, "
                    "and let retail freely trade offshore USD stablecoins like USDT'."
                ),
            },
        ],
        report_markdown=(
            "## Executive Verdict\n"
            "**High Confidence (Demo Replay Snapshot):** Under Hong Kong's Stablecoins Ordinance (Cap. 656), "
            "licensed FRS issuers must hold **HK$25 million** minimum paid-up capital, maintain **100% segregated "
            "liquid reserves**, are **strictly prohibited from paying interest** to holders, and only HKMA-licensed "
            "stablecoins may be offered to retail investors [1][2]. Media digests claiming HK$5M capital, interest-bearing "
            "stablecoins, or unrestricted retail USDT access directly contradict Tier 1 HKMA rules [1][2][3][4].\n\n"
            "## Multi-Source Verification Matrix\n"
            "| Claim / Key Dimension | Verified Finding | Agreement Status | Confidence | Sources |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| Minimum Paid-Up Capital | HK$25M for HKMA FRS issuers (HK$5M applies only to SFC VATPs) | ⚠️ Conflict | High | [1], [3], [4] |\n"
            "| Interest / Yield to Holders | Strictly prohibited for licensed FRS issuers (distinct from SFC staking) | ⚠️ Conflict | High | [1], [3], [4] |\n"
            "| Retail Offering Scope | Only HKMA-licensed issuers' stablecoins allowed for retail; unlicensed limited to PIs | ⚠️ Conflict | High | [2], [4] |\n"
            "| Reserve Backing | 100% backed by segregated high-quality liquid assets | ✅ Consensus | High | [1] |\n\n"
            "## Conflict & Risk Callouts\n"
            "- ⚠️ Conflict Detected — **Capital & Interest Red Lines**: Tier 3 summary [4] conflates SFC VATP rules (HK$5M / staking) [3] with HKMA Cap. 656 (HK$25M / strict ban on interest) [1].\n"
            "- ⚠️ Conflict Detected — **Retail Marketing Compliance**: Claiming retail can freely buy unlicensed offshore stablecoins violates HKMA's retail offering restriction [2][4].\n\n"
            "## Detailed Synthesis\n"
            "### 1. Statutory Capital & Interest Ban\n"
            "Cap. 656 sets a HK$25M floor for non-bank FRS issuers and prohibits paying interest on circulating stablecoins [1].\n"
            "### 2. Retail Access Boundary\n"
            "Retail distribution requires the issuer itself to hold an HKMA FRS license; unlicensed stablecoins are confined to professional investors (PIs) [2].\n\n"
            "## Actionable Follow-up Recommendations\n"
            "- Confirm target product structure does not embed holder yield or rely on SFC VATP staking rules.\n"
            "- Restrict unlicensed offshore stablecoin distribution workflows to verified Professional Investors (PIs).\n\n"
            "## Source Provenance Log\n"
            "- **[1]** HKMA — Stablecoin Issuers Regime — *Tier 1 (Official/Primary)* — https://www.hkma.gov.hk/eng/key-functions/international-financial-centre/stablecoin-issuers/\n"
            "- **[2]** HKMA Implementation Press Release — *Tier 1 (Official/Primary)* — https://www.hkma.gov.hk/eng/news-and-media/press-releases/2025/07/20250729-4/\n"
            "- **[3]** SFC — VATP Rules — *Tier 1 (Official/Primary)* — https://www.sfc.hk/en/Rules-and-standards/Virtual-assets\n"
            "- **[4]** Secondary Web3 Digest — *Tier 3 (Secondary/Web)* — https://example-fintech-digest.invalid/hk-stablecoin-yield-myth"
        ),
    ),
    DemoScenario(
        id="hkma_stablecoin_zh",
        label="香港《稳定币条例》合规核验 (中文)",
        topic="核验香港金管局（HKMA）《稳定币条例》下法币稳定币发行人的最低实缴资本、储备资产与计息规定，并核查第三方媒体关于「零售买 USDT/生息稳定币」的说法是否存在口径冲突。",
        intent_summary="核验 HKMA Cap. 656 资本金、禁止向持有人派息及零售准入限制，识别媒体误读。",
        queries=[
            {
                "id": "Q1",
                "angle": "Primary/Official",
                "query": "site:hkma.gov.hk 稳定币条例 2500万港元 禁止计息 储备资产",
            },
            {
                "id": "Q2",
                "angle": "Counter-Evidence/Nuance",
                "query": "香港 稳定币 派息 零售 买USDT 500万港元 口径冲突",
            },
        ],
        sources=[
            {
                "id": 1,
                "title": "香港金融管理局（HKMA）—《稳定币条例》及持牌发行人监管制度",
                "url": "https://www.hkma.gov.hk/eng/key-functions/international-financial-centre/stablecoin-issuers/",
                "tier": "Tier 1 (Official/Primary)",
                "excerpt": "持牌法币稳定币发行人须维持不少于 2,500 万港元最低缴足股本（认可机构豁免）、100% 优质高流动性储备隔离，且严禁向稳定币持有人支付利息。",
            },
            {
                "id": 2,
                "title": "HKMA 制度实施官方新闻稿 — 零售准入与无牌稳定币限制",
                "url": "https://www.hkma.gov.hk/eng/news-and-media/press-releases/2025/07/20250729-4/",
                "tier": "Tier 1 (Official/Primary)",
                "excerpt": "仅获 HKMA 发牌的法币稳定币方可向香港零售投资者要约销售；未持牌境外稳定币仅限专业投资者（PI）。",
            },
            {
                "id": 3,
                "title": "第三方财经快讯 —《8月起香港散户可合规买生息稳定币》",
                "url": "https://example-fintech-digest.invalid/hk-stablecoin-zh-myth",
                "tier": "Tier 3 (Secondary/Web)",
                "excerpt": "混淆 SFC 质押指引与 HKMA 稳定币条例，宣称“最低资本仅 500 万且可向散户提供生息美元稳定币”。",
            },
        ],
        report_markdown=(
            "## Executive Verdict\n"
            "**高置信度（内置演示回放快照）：** 根据香港金管局（HKMA）《稳定币条例》(Cap. 656)，持牌法币稳定币发行人最低缴足股本为 **2,500 万港元**，"
            "储备资产须 **100% 全额隔离覆盖**，**严禁向持有人支付利息**，且仅 **HKMA 持牌发行人** 的稳定币可面向零售销售 [1][2]。"
            "第三方媒体称“仅需 500 万、可生息、散户随便买无牌 USDT”均属于高危违规误导 [1][2][3]。\n\n"
            "## Multi-Source Verification Matrix\n"
            "| 核验维度 | 核验结论 | 一致性状态 | 置信度 | 来源 |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 最低实缴股本 | 2,500 万港元（认可机构豁免）；500 万仅适用于 SFC 交易所牌照 | ⚠️ Conflict | High | [1], [3] |\n"
            "| 向持有人派息 / 生息 | 法定严禁支付任何利息（不同于 SFC 质押服务） | ⚠️ Conflict | High | [1], [3] |\n"
            "| 零售投资者可买范围 | 仅限 HKMA 持牌稳定币；无牌境外稳定币仅限专业投资者 (PI) | ⚠️ Conflict | High | [2], [3] |\n\n"
            "## Conflict & Risk Callouts\n"
            "- ⚠️ Conflict Detected — **合规红线冲突（派息禁令 & 零售准入）**：Tier 3 媒体 [3] 将 SFC 质押与 HKMA 稳定币混淆，且忽略无牌稳定币仅限 PI 的红线 [1][2]。\n\n"
            "## Detailed Synthesis\n"
            "### 1. 资本门槛与计息禁止条款\n"
            "HKMA 对发行人施加 2,500 万港元实缴股本硬门槛并禁止向持币人派息，旨在防止类存款挤兑风险 [1]。\n\n"
            "## Actionable Follow-up Recommendations\n"
            "- 在合规审核中一票否决任何“持币生息”产品设计描述。\n"
            "- 对非 HKMA 持牌稳定币交易通道强制开启专业投资者（PI）身份核验。\n\n"
            "## Source Provenance Log\n"
            "- **[1]** HKMA — 稳定币发行人监管制度 — *Tier 1 (Official/Primary)* — https://www.hkma.gov.hk/eng/key-functions/international-financial-centre/stablecoin-issuers/\n"
            "- **[2]** HKMA — 制度实施新闻稿 — *Tier 1 (Official/Primary)* — https://www.hkma.gov.hk/eng/news-and-media/press-releases/2025/07/20250729-4/\n"
            "- **[3]** 第三方财经快讯 — *Tier 3 (Secondary/Web)* — https://example-fintech-digest.invalid/hk-stablecoin-zh-myth"
        ),
    ),
    DemoScenario(
        id="new_cies_rules",
        label="New CIES 房产上限与新规 (中文)",
        topic="核验香港「新资本投资者入境计划（New CIES）」最新 3,000 万港元投资要求：净资产审核期、住宅与非住宅房产计入上限、单套豪宅门槛，以及指定账户交易新规，标出中介宣传与港府官方公告之间的口径冲突。",
        intent_summary="核验 New CIES 净资产持有期、1500万房产总上限与1000万住宅子上限、以及指定账户直购规则。",
        queries=[
            {
                "id": "Q1",
                "angle": "Primary/Official",
                "query": "site:info.gov.hk New CIES 1500万 住宅 1000万 3000万 6个月",
            },
            {
                "id": "Q2",
                "angle": "Counter-Evidence/Nuance",
                "query": "香港新投资移民 买住宅 抵扣1500万 5000万门槛 指定账户 转仓 口径差异",
            },
        ],
        sources=[
            {
                "id": 1,
                "title": "香港特区政府新闻公报 — New CIES 规则更新与实施细则",
                "url": "https://www.info.gov.hk/gia/general/202612/02/P2026120100492.htm",
                "tier": "Tier 1 (Official/Primary)",
                "excerpt": "房地产总计入上限提升至 1,500 万港元，但住宅房地产子上限仍为 1,000 万港元（单一住宅成交价门槛下调至 3,000 万港元），净资产审核期为申请前连续 6 个月。",
            },
            {
                "id": 2,
                "title": "投资推广署（InvestHK）— New CIES 官方门户规则",
                "url": "https://www.newcies.gov.hk/en/index.html",
                "tier": "Tier 1 (Official/Primary)",
                "excerpt": "合资格金融资产须通过指定账户直接购入及持有，不接受将非指定账户原有存量股票直接转仓充抵。",
            },
            {
                "id": 3,
                "title": "第三方中介推广文 —《新政买一套3000万住宅直接抵1500万》",
                "url": "https://example-wealth-agency.invalid/new-cies-myth",
                "tier": "Tier 3 (Secondary/Web)",
                "excerpt": "中介软文声称买一套 3,000 万港元住宅即可计入 1,500 万额度，且仍沿用“连续 24 个月个人独资资产证明”及“存量港股可转仓”旧操作。",
            },
        ],
        report_markdown=(
            "## Executive Verdict\n"
            "**高置信度（内置演示回放快照）：** 根据港府新闻公报及 InvestHK 最新细则，New CIES 虽将房产总计入上限提高至 **1,500 万港元**，但**住宅子上限仍锁定为 1,000 万港元**（剩余 500 万须为非住宅商业/工业物业），单一住宅门槛已调低至 **3,000 万港元**，净资产审查期已缩至 **6 个月**，且 **不接受非指定账户存量股票转仓** [1][2]。中介软文存在 500 万住宅额度误算与转仓拒签高风险 [3]。\n\n"
            "## Multi-Source Verification Matrix\n"
            "| 核验维度 | 核验结论 | 一致性状态 | 置信度 | 来源 |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 住宅 vs 房产总上限 | 总上限 1,500 万港元，但住宅子上限仅 1,000 万港元（中介误称住宅可抵 1,500 万） | ⚠️ Conflict | High | [1], [3] |\n"
            "| 净资产审核期 | 申请前连续 6 个月持有 3,000 万港元净资产（旧攻略仍写 24 个月） | ⚠️ Conflict | High | [1], [3] |\n"
            "| 存量股票转仓入账 | 须通过指定账户直接交易，不接受非指定账户买入后再转入 | ⚠️ Conflict | High | [2], [3] |\n\n"
            "## Conflict & Risk Callouts\n"
            "- ⚠️ Conflict Detected — **住宅子上限误算 500 万**：Tier 3 中介文 [3] 将 1,500 万房产总上限套用于纯住宅，忽略 1,000 万住宅子上限 [1]。\n"
            "- ⚠️ Conflict Detected — **转仓入账拒签风险**：仍按旧口径操作存量股票转仓将导致资产不获认定 [2][3]。\n\n"
            "## Detailed Synthesis\n"
            "### 1. 物业配比与审查期新政\n"
            "若客户购入 3,000 万港元住宅，最高仅能计入 1,000 万港元额度；要满额使用 1,500 万房产上限，须另行配置至少 500 万港元非住宅物业 [1]。\n\n"
            "## Actionable Follow-up Recommendations\n"
            "- 重新核算客户 3,000 万港元资产配置表：住宅最多计 1,000 万 + 商铺/写字楼（至多 500 万）+ 指定账户新购金融资产。\n"
            "- 提醒私人银行托管团队切勿使用转仓方式归集金融资产 [2]。\n\n"
            "## Source Provenance Log\n"
            "- **[1]** 香港特区政府新闻公报 — *Tier 1 (Official/Primary)* — https://www.info.gov.hk/gia/general/202612/02/P2026120100492.htm\n"
            "- **[2]** InvestHK — New CIES Portal — *Tier 1 (Official/Primary)* — https://www.newcies.gov.hk/en/index.html\n"
            "- **[3]** 第三方中介推广文 — *Tier 3 (Secondary/Web)* — https://example-wealth-agency.invalid/new-cies-myth"
        ),
    ),
    DemoScenario(
        id="wmc_2_quota",
        label="大湾区跨境理财通 2.0 额度核验 (中文)",
        topic="核验粤港澳大湾区「跨境理财通 2.0」个人 300 万元人民币投资额度在「同时通过银行和券商参与」时的拆分规则、额度按净汇出还是市值波动扣减，排查机构宣传页与 HKMA 官方指引的口径冲突。",
        intent_summary="核验跨境理财通 2.0 银行+券商双通道 150 万+150 万拆分机制及净汇出计算原则。",
        queries=[
            {
                "id": "Q1",
                "angle": "Primary/Official",
                "query": "site:hkma.gov.hk 跨境理财通 2.0 300万 银行 券商 150万 净汇出",
            },
            {
                "id": "Q2",
                "angle": "Counter-Evidence/Nuance",
                "query": "跨境理财通 2.0 券商 独享300万 市值超300万 平仓 误区",
            },
        ],
        sources=[
            {
                "id": 1,
                "title": "HKMA — Cross-boundary Wealth Management Connect (WMC 2.0) Official Framework",
                "url": "https://www.hkma.gov.hk/eng/key-functions/international-financial-centre/wealth-management-connect/",
                "tier": "Tier 1 (Official/Primary)",
                "excerpt": (
                    "Individual investor quota is RMB 3 million. If an investor participates via both one bank "
                    "and one licensed securities firm, the individual quota is split equally at RMB 1.5 million each. "
                    "Quota usage is calculated on cumulative net remittance, not market value fluctuations."
                ),
            },
            {
                "id": 2,
                "title": "券商营销页 —《理财通 2.0 券商通道独享 300 万额度》",
                "url": "https://example-broker-promo.invalid/wmc-3m-claim",
                "tier": "Tier 3 (Secondary/Web)",
                "excerpt": "广告暗示“在银行已有理财通账户仍可在券商再开 300 万”，并称“市值涨超 300 万将被强制减仓”。",
            },
        ],
        report_markdown=(
            "## Executive Verdict\n"
            "**高置信度（内置演示回放快照）：** 根据 HKMA《跨境理财通 2.0》官方细则，个人总额度为 **300 万元人民币**；若同时通过**一家银行和一家券商**参与，双方各自上限为 **150 万 + 150 万元**（不可在单侧用满 300 万，更不是叠加至 600 万）；且额度严格按**跨境净汇出额**计算，投资盈利滚存不占新额度也不会触发强制平仓 [1]。\n\n"
            "## Multi-Source Verification Matrix\n"
            "| 核验维度 | 核验结论 | 一致性状态 | 置信度 | 来源 |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 银行 + 券商双通道额度 | 总额度 300 万；双通道并行时各分 150 万（宣传“独享/叠加”有误） | ⚠️ Conflict | High | [1], [2] |\n"
            "| 市值涨跌对额度影响 | 按累计净汇出计算，账户浮盈超 300 万不占额度亦不平仓 | ⚠️ Conflict | High | [1], [2] |\n\n"
            "## Conflict & Risk Callouts\n"
            "- ⚠️ Conflict Detected — **双通道额度拆分误导**：Tier 3 营销页 [2] 忽略“银行+券商各限 150 万”的硬上限规则 [1]。\n\n"
            "## Detailed Synthesis\n"
            "### 1. 闭环汇划与通道拆分\n"
            "监管层允许投资者在“单一渠道 300 万”或“银行 150 万 + 券商 150 万”间二选一，且仅统计资金跨境净汇出 [1]。\n\n"
            "## Actionable Follow-up Recommendations\n"
            "- 开户前向客户提示：若已在合作银行开立理财通，再开券商通道时单边上限将锁定为 150 万人民币 [1]。\n\n"
            "## Source Provenance Log\n"
            "- **[1]** HKMA — Wealth Management Connect Official Page — *Tier 1 (Official/Primary)* — https://www.hkma.gov.hk/eng/key-functions/international-financial-centre/wealth-management-connect/\n"
            "- **[2]** 券商营销页 — *Tier 3 (Secondary/Web)* — https://example-broker-promo.invalid/wmc-3m-claim"
        ),
    ),
]


def match_demo_scenario(topic: str) -> DemoScenario:
    """Select the closest built-in demo scenario for a topic (EN / 简中 / 繁中 HK)."""
    cleaned = topic.strip()
    lower = cleaned.lower()
    for scenario in DEMO_SCENARIOS:
        if lower == scenario.id.lower():
            return scenario

    cies_tokens = ("新资本", "新資本", "住宅", "物業", "物业", "3,000 万", "3,000 萬", "3000万", "3000萬")
    if re.search(r"\bcies\b", lower) or any(tok in cleaned for tok in cies_tokens):
        return DEMO_SCENARIOS[2]

    wmc_tokens = ("理财通", "理財通", "150 万", "150 萬", "150万", "150萬", "双通道", "雙通道")
    if re.search(r"\bwmc\b", lower) or "wealth management connect" in lower or any(tok in cleaned for tok in wmc_tokens):
        return DEMO_SCENARIOS[3]

    if any("\u4e00" <= ch <= "\u9fff" for ch in cleaned):
        return DEMO_SCENARIOS[1]
    return DEMO_SCENARIOS[0]
