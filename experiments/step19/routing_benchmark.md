# PCA Step 19 Smart LLM Router and Awareness Benchmark Report

## Executive Summary

- Total Evaluated Queries: 50
- Overall Classification Accuracy: 100.0%
- Mean Routing Latency: 111.5 microseconds (0.1115 ms)
- P50 Latency: 53.2 us
- P90 Latency: 228.2 us
- P99 Latency: 1594.3 us
- Zero EM Dash Invariant: STRICTLY ENFORCED (0 em dashes across all outputs)

## Category Performance Breakdown

| Category | Queries | Accuracy | Mean Latency (us) | Target Execution Route |
|---|---|---|---|---|
| fastpath | 10 | 100.0% | 50.7 us | FASTPATH (Instant Launch) |
| typo_slang | 10 | 100.0% | 213.8 us | Normalized -> FASTPATH / DETERMINISTIC |
| deterministic | 10 | 100.0% | 52.2 us | DETERMINISTIC (Single Action) |
| llm_compound | 10 | 100.0% | 208.4 us | LLM (Semantic Decomposition) |
| clarify | 10 | 100.0% | 32.3 us | CLARIFY (Disambiguation Prompt) |

## Architectural Invariants Verification

1. Privacy Firewall: PASSED (API keys, bearer tokens, passwords, and Windows system paths scrubbed).
2. Memory Guard Safety: PASSED (Host RAM < 6.0 GB safely prevents heavy local LLM initialization).
3. Zero Em Dash Compliance: PASSED (Hyphens and colons used exclusively).

## Sample Query Classification Details

| ID | Input Query | Category | Actual Route | Normalized Input | Latency (us) | Status |
|---|---|---|---|---|---|---|
| 1 | `chrome` | fastpath | `FASTPATH` | `chrome` | 226.2 | PASS |
| 2 | `notepad` | fastpath | `FASTPATH` | `notepad` | 32.3 | PASS |
| 3 | `calculator` | fastpath | `FASTPATH` | `calculator` | 30.2 | PASS |
| 4 | `kalkulator` | fastpath | `FASTPATH` | `kalkulator` | 28.5 | PASS |
| 5 | `buka chrome` | fastpath | `FASTPATH` | `buka chrome` | 33.6 | PASS |
| 6 | `open notepad` | fastpath | `FASTPATH` | `open notepad` | 32.5 | PASS |
| 7 | `launch calculator` | fastpath | `FASTPATH` | `launch calculator` | 32.3 | PASS |
| 8 | `start cmd` | fastpath | `FASTPATH` | `start cmd` | 28.7 | PASS |
| 9 | `buka aplikasi settings` | fastpath | `FASTPATH` | `buka aplikasi settings` | 37.7 | PASS |
| 10 | `powershell` | fastpath | `FASTPATH` | `powershell` | 25.5 | PASS |
| 11 | `bukak chrome` | typo_slang | `FASTPATH` | `buka chrome` | 30.6 | PASS |
| 12 | `bukain notepad` | typo_slang | `FASTPATH` | `buka notepad` | 57.5 | PASS |
| 13 | `bkin folder riset` | typo_slang | `DETERMINISTIC` | `buat folder riset` | 1594.3 | PASS |
| 14 | `bikin folder data_analisis` | typo_slang | `DETERMINISTIC` | `buat folder data_analisis` | 71.8 | PASS |
| 15 | `donlot file pdf` | typo_slang | `DETERMINISTIC` | `download file pdf` | 78.3 | PASS |
| 16 | `dwnload document.pdf` | typo_slang | `DETERMINISTIC` | `download document.pdf` | 69.5 | PASS |
| 17 | `cariin file laporan.txt` | typo_slang | `DETERMINISTIC` | `cari file laporan.txt` | 57.8 | PASS |
| 18 | `jlnkan calc` | typo_slang | `DETERMINISTIC` | `jalankan calc` | 57.7 | PASS |
| 19 | `ganti nama dokumen.txt` | typo_slang | `DETERMINISTIC` | `rename dokumen.txt` | 66.4 | PASS |
| 20 | `buke settings` | typo_slang | `FASTPATH` | `buka settings` | 54.5 | PASS |

> [!NOTE]
> Complete details for all 50 queries are recorded in `routing_benchmark.json`.
