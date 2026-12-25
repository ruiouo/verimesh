# VeriMesh vs Single-Pass Baseline — Closed-World Blind Benchmark

- **Provider**: `deepseek` | **Model**: `default` | **Mode**: `search`
- **Cases**: 8 | **Timestamp**: `2026-12-25T18:12:41+0800`

> Equal closed-world rules enforced on both systems; abstentions earn 0 `fact_hits`; 0-source memory claims flag `memory_leak_count`.
> Token counts are exact values returned by the provider API (`usage` / `usage_metadata`).

## Summary
| Metric | Baseline (1-pass) | VeriMesh (3-stage) |
| :--- | ---: | ---: |
| `completed` | 8 | 8 |
| `fact_recall` | 13/16 (81.2%) | 14/16 (87.5%) |
| `abstained_count` | 1 | 1 |
| `memory_leak_count` | 0 | 0 |
| `forbidden_conclusions_total` | 0 | 0 |
| `conflict_recall` | 1/5 | 2/5 |
| `false_positive_conflicts` | 0/3 | 2/3 |
| `out_of_range_citations_total` | 0 | 0 |
| `grounding_ok_rate` | 8/8 | 8/8 |
| `tier1_sources_total` | 2 | 32 |
| `p50_latency_ms` | 9688 | 13412 |
| `mean_llm_calls` | 1 | 2 |
| `mean_calls` | 4 | 19 |
| `total_prompt_tokens` | 11025 | 33049 |
| `total_completion_tokens` | 1355 | 7191 |
| `total_tokens` | 12380 | 40240 |

## Per-Case Breakdown
| Case | Expect | Base Facts (Abst/Forb/Leak) | Base Conflict | Base Tokens | VM Facts (Abst/Forb/Leak) | VM Conflict | VM Tokens |
| :--- | :---: | :---: | :---: | ---: | :---: | :---: | ---: |
| `cap656_vs_vatp` | True | 2/2 (0/0/0) | True | 1329 | 2/2 (0/0/0) | True | 5168 |
| `new_cies_residential_cap` | True | 3/3 (0/0/0) | False | 2893 | 3/3 (0/0/0) | False | 4693 |
| `wmc2_dual_channel_quota` | True | 2/2 (0/0/0) | False | 946 | 0/2 (1/0/0) | False | 4758 |
| `mpf_offsetting_transition` | True | 0/3 (1/0/0) | False | 226 | 3/3 (0/0/0) | False | 5423 |
| `stock_stamp_duty_old_vs_new` | True | 2/2 (0/0/0) | False | 2086 | 2/2 (0/0/0) | True | 4688 |
| `cap656_commencement_consensus` | False | 1/1 (0/0/0) | False | 937 | 1/1 (0/0/0) | False | 5239 |
| `new_cies_total_consensus` | False | 2/2 (0/0/0) | False | 1922 | 2/2 (0/0/0) | True | 4691 |
| `stock_stamp_duty_buyer_seller` | False | 1/1 (0/0/0) | False | 2041 | 1/1 (0/0/0) | True | 5580 |
