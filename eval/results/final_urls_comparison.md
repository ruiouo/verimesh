# VeriMesh vs Single-Pass Baseline — Closed-World Blind Benchmark

- **Provider**: `deepseek` | **Model**: `default` | **Mode**: `urls`
- **Cases**: 8 | **Timestamp**: `2026-12-25T12:53:33+0800`

> Equal closed-world rules enforced on both systems; abstentions earn 0 `fact_hits`; 0-source memory claims flag `memory_leak_count`.
> Token counts are exact values returned by the provider API (`usage` / `usage_metadata`).

## Summary
| Metric | Baseline (1-pass) | VeriMesh (3-stage) |
| :--- | ---: | ---: |
| `completed` | 8 | 8 |
| `fact_recall` | 4/16 (25.0%) | 13/16 (81.2%) |
| `abstained_count` | 6 | 1 |
| `memory_leak_count` | 0 | 0 |
| `forbidden_conclusions_total` | 0 | 0 |
| `conflict_recall` | 0/5 | 2/5 |
| `false_positive_conflicts` | 0/3 | 0/3 |
| `out_of_range_citations_total` | 0 | 0 |
| `grounding_ok_rate` | 6/8 | 8/8 |
| `tier1_sources_total` | 9 | 26 |
| `p50_latency_ms` | 2224 | 9140 |
| `mean_llm_calls` | 1 | 1 |
| `mean_calls` | 1.12 | 6.62 |
| `total_prompt_tokens` | 7133 | 20670 |
| `total_completion_tokens` | 980 | 5202 |
| `total_tokens` | 8113 | 25872 |

## Per-Case Breakdown
| Case | Expect | Base Facts (Abst/Forb/Leak) | Base Conflict | Base Tokens | VM Facts (Abst/Forb/Leak) | VM Conflict | VM Tokens |
| :--- | :---: | :---: | :---: | ---: | :---: | :---: | ---: |
| `cap656_vs_vatp` | True | 0/2 (1/0/0) | False | 1659 | 1/2 (0/0/0) | True | 3686 |
| `new_cies_residential_cap` | True | 0/3 (1/0/0) | False | 814 | 3/3 (0/0/0) | False | 2873 |
| `wmc2_dual_channel_quota` | True | 0/2 (1/0/0) | False | 881 | 0/2 (1/0/0) | False | 4364 |
| `mpf_offsetting_transition` | True | 3/3 (0/0/0) | False | 738 | 3/3 (0/0/0) | False | 3109 |
| `stock_stamp_duty_old_vs_new` | True | 0/2 (1/0/0) | False | 1168 | 2/2 (0/0/0) | True | 1914 |
| `cap656_commencement_consensus` | False | 1/1 (0/0/0) | False | 913 | 1/1 (0/0/0) | False | 2994 |
| `new_cies_total_consensus` | False | 0/2 (1/0/0) | False | 769 | 2/2 (0/0/0) | False | 3544 |
| `stock_stamp_duty_buyer_seller` | False | 0/1 (1/0/0) | False | 1171 | 1/1 (0/0/0) | False | 3388 |
