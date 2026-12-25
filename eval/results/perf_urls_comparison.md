# VeriMesh vs Single-Pass Baseline — Closed-World Blind Benchmark

- **Provider**: `deepseek` | **Model**: `default` | **Mode**: `urls`
- **Cases**: 8 | **Timestamp**: `2026-12-25T13:11:35+0800`

> Equal closed-world rules enforced on both systems; abstentions earn 0 `fact_hits`; 0-source memory claims flag `memory_leak_count`.
> Token counts are exact values returned by the provider API (`usage` / `usage_metadata`).

## Summary
| Metric | Baseline (1-pass) | VeriMesh (3-stage) |
| :--- | ---: | ---: |
| `completed` | 8 | 8 |
| `fact_recall` | 4/16 (25.0%) | 12/16 (75.0%) |
| `abstained_count` | 6 | 2 |
| `memory_leak_count` | 0 | 0 |
| `forbidden_conclusions_total` | 0 | 0 |
| `conflict_recall` | 1/5 | 3/5 |
| `false_positive_conflicts` | 0/3 | 0/3 |
| `out_of_range_citations_total` | 0 | 0 |
| `grounding_ok_rate` | 8/8 | 8/8 |
| `tier1_sources_total` | 9 | 25 |
| `p50_latency_ms` | 2534 | 7186 |
| `mean_llm_calls` | 1 | 1 |
| `mean_calls` | 1.12 | 6.38 |
| `total_prompt_tokens` | 7133 | 16846 |
| `total_completion_tokens` | 1007 | 4528 |
| `total_tokens` | 8140 | 21374 |

## Per-Case Breakdown
| Case | Expect | Base Facts (Abst/Forb/Leak) | Base Conflict | Base Tokens | VM Facts (Abst/Forb/Leak) | VM Conflict | VM Tokens |
| :--- | :---: | :---: | :---: | ---: | :---: | :---: | ---: |
| `cap656_vs_vatp` | True | 0/2 (1/0/0) | True | 1693 | 1/2 (0/0/0) | True | 3055 |
| `new_cies_residential_cap` | True | 0/3 (1/0/0) | False | 797 | 3/3 (0/0/0) | True | 2509 |
| `wmc2_dual_channel_quota` | True | 0/2 (1/0/0) | False | 889 | 0/2 (1/0/0) | False | 3115 |
| `mpf_offsetting_transition` | True | 3/3 (0/0/0) | False | 759 | 3/3 (0/0/0) | False | 2689 |
| `stock_stamp_duty_old_vs_new` | True | 0/2 (1/0/0) | False | 1169 | 2/2 (0/0/0) | True | 1601 |
| `cap656_commencement_consensus` | False | 1/1 (0/0/0) | False | 913 | 1/1 (0/0/0) | False | 2502 |
| `new_cies_total_consensus` | False | 0/2 (1/0/0) | False | 749 | 2/2 (0/0/0) | False | 3035 |
| `stock_stamp_duty_buyer_seller` | False | 0/1 (1/0/0) | False | 1171 | 0/1 (1/0/0) | False | 2868 |
