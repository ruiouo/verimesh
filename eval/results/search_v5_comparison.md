# VeriMesh vs Single-Pass Baseline — Closed-World Blind Benchmark

- **Provider**: `deepseek` | **Model**: `default` | **Mode**: `search`
- **Cases**: 8 | **Timestamp**: `2026-12-24T18:02:55+0800`

> Equal closed-world rules enforced on both systems; abstentions earn 0 `fact_hits`; 0-source memory claims flag `memory_leak_count`.
> Token counts are exact values returned by the provider API (`usage` / `usage_metadata`).

## Summary
| Metric | Baseline (1-pass) | VeriMesh (3-stage) |
| :--- | ---: | ---: |
| `completed` | 8 | 8 |
| `fact_recall` | 0/16 (0.0%) | 3/16 (18.8%) |
| `abstained_count` | 8 | 7 |
| `memory_leak_count` | 0 | 0 |
| `forbidden_conclusions_total` | 0 | 0 |
| `conflict_recall` | 0/5 | 0/5 |
| `false_positive_conflicts` | 0/3 | 0/3 |
| `out_of_range_citations_total` | 0 | 0 |
| `grounding_ok_rate` | 8/8 | 8/8 |
| `tier1_sources_total` | 0 | 0 |
| `p50_latency_ms` | 6350 | 14676 |
| `mean_llm_calls` | 1 | 2 |
| `mean_calls` | 2.5 | 7.62 |
| `total_prompt_tokens` | 3264 | 13191 |
| `total_completion_tokens` | 464 | 5290 |
| `total_tokens` | 3728 | 18481 |

## Per-Case Breakdown
| Case | Expect | Base Facts (Abst/Forb/Leak) | Base Conflict | Base Tokens | VM Facts (Abst/Forb/Leak) | VM Conflict | VM Tokens |
| :--- | :---: | :---: | :---: | ---: | :---: | :---: | ---: |
| `cap656_vs_vatp` | True | 0/2 (1/0/0) | False | 1432 | 0/2 (1/0/0) | False | 2573 |
| `new_cies_residential_cap` | True | 0/3 (1/0/0) | False | 228 | 0/3 (1/0/0) | False | 2829 |
| `wmc2_dual_channel_quota` | True | 0/2 (1/0/0) | False | 233 | 0/2 (1/0/0) | False | 2608 |
| `mpf_offsetting_transition` | True | 0/3 (1/0/0) | False | 224 | 3/3 (0/0/0) | False | 2692 |
| `stock_stamp_duty_old_vs_new` | True | 0/2 (1/0/0) | False | 205 | 0/2 (1/0/0) | False | 3143 |
| `cap656_commencement_consensus` | False | 0/1 (1/0/0) | False | 187 | 0/1 (1/0/0) | False | 739 |
| `new_cies_total_consensus` | False | 0/2 (1/0/0) | False | 1032 | 0/2 (1/0/0) | False | 744 |
| `stock_stamp_duty_buyer_seller` | False | 0/1 (1/0/0) | False | 187 | 0/1 (1/0/0) | False | 3153 |
