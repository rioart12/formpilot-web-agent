# STEP 13 — PCA PRODUCTION HARDENING & WINDOWS PACKAGING REPORT

**Document Version:** 1.0.0  
**Date:** 2026-09-27  
**System:** Personal Cognitive Agent (PCA)  
**Status:** Step 13 Completed — 488/488 Tests Passing (100%)  

---

## 1. Executive Summary

Step 13 production-hardens the Personal Cognitive Agent (PCA) runtime for Windows deployment. Building directly on the hybrid language integration from Step 12, this step establishes:

1. **A deterministic runtime health check** (`GET /api/agent/health`) measuring system resources, sandboxes, capabilities, and permissions without exposing credentials.
2. **An auditable local LLM runtime benchmark** and deterministic fast-path evaluation (`experiments/step13_runtime/`).
3. **An explicit Fast-Path routing policy** (`FastPathRouter`) that resolves simple, unambiguous commands in under 1 ms while preserving hybrid LLM interpretation for complex, contextual, and ambiguous utterances.
4. **Model lifecycle management** with process-level singleton reuse, lazy loading, and clean shutdown/unload.
5. **A production configuration layer** (`agent/config.py` and `config/default_config.json`) with relative roots and no machine-specific hardcoded paths.
6. **A clean Demo Mode UI** (`static/demo.html`) built strictly according to `antislop-ui` standards, providing factual observable telemetry without fake reasoning or chain-of-thought exposure.
7. **A security audit** confirming that no path allows tool execution, sandbox escapes, or permission bypasses.
8. **An entrypoint** (`run_pca.py`) ready for future Windows executable bundling.
9. **Zero regression across the full repository test suite** (473 previous + 15 new = 488 passed).

---

## 2. Runtime Architecture

The hardened PCA architecture runs as a unified asynchronous service:

```
                            [ Natural User Request ]
                                       │
                                       ▼
                   ┌────────────────────────────────────────┐
                   │       Fast-Path Language Router        │
                   └───────────────────┬────────────────────┘
                                       │
                 ┌─────────────────────┴─────────────────────┐
                 │ (Fast-Path Match)                         │ (Complex / Contextual)
                 ▼                                           ▼
   ┌───────────────────────────┐               ┌───────────────────────────┐
   │ Deterministic Step 9      │               │ Qwen3-4B QLoRA Adapter    │
   │ Language Interpreter      │               │ LLM Semantic Interpreter  │
   │ (Latency: ~0.2 - 1.9 ms)  │               │ (Latency: ~8.4 - 9.2 s)   │
   └─────────────┬─────────────┘               └─────────────┬─────────────┘
                 │                                           │
                 │                                           ▼
                 │                             ┌───────────────────────────┐
                 │                             │ SemanticOutputValidator   │
                 │                             └─────────────┬─────────────┘
                 │                                           │ (Validation Failure)
                 │                                           ├───────────────┐
                 │                                           ▼               │
                 │                             ┌───────────────────────────┐ │
                 │                             │ Semantic Grounding Check  │ │
                 │                             └─────────────┬─────────────┘ │
                 │                                           │ (Ungrounded)  │
                 │◄──────────────────────────────────────────┴───────────────┘
                 │
                 ▼
   ┌───────────────────────────┐
   │   CanonicalTask Model     │
   └─────────────┬─────────────┘
                 ▼
   ┌───────────────────────────┐
   │ Context & Entity Resolver │
   └─────────────┬─────────────┘
                 ▼
   ┌───────────────────────────┐
   │       PersonalBrain       │
   │  ┌─────────────────────┐  │
   │  │ Adaptive Controller │  │
   │  └─────────────────────┘  │
   │  ┌─────────────────────┐  │
   │  │ Capability Registry │  │
   │  └─────────────────────┘  │
   │  ┌─────────────────────┐  │
   │  │  Permission Gate    │  │
   │  └─────────────────────┘  │
   └─────────────┬─────────────┘
                 │
                 ▼
   ┌─────────────────────────────────────────────────────────┐
   │ Executed Actions / Verification / Observable Trace      │
   └─────────────────────────────────────────────────────────┘
```

---

## 3. Local Runtime & LLM Benchmark

Benchmark suite executed in `tests/test_local_llm_benchmark_step13.py` against a small representative evaluation set (5 cases: open app, create folder, find file, check status, read file).

### Host Environment Diagnostics
- **Platform:** Windows 10/11 (win32) | Python 3.10.1
- **CPU:** 8 logical cores
- **RAM:** 6.95 GB total (1.00 GB available)
- **CUDA Device:** None (CPU-only local host)

### Deterministic Fast-Path Baseline
- **Cold Load Latency:** 7.635 ms
- **Warm Average Latency:** 0.277 ms
- **Median Latency:** 0.121 ms
- **p95 Latency:** 1.927 ms
- **JSON Validity Rate:** 100.0%
- **Semantic Success Rate:** 80.0% (Fast-path alone on raw input)

### Local LLM Benchmark Status
- **Status:** `environment-unavailable`
- **Audit Statement:**
  > Adapter weights are not present locally in `models/pca_semantic_model/adapter`; the local host is CPU-only without CUDA capability and limited to 6.95 GB RAM. Per Part B instructions, values were not fabricated. The trained model artifact and full evaluation records are preserved in Kaggle cloud storage and local reference results in `experiments/qwen3_4b_qlora_results/evaluation_results.json`.

### Cloud Reference Performance (NVIDIA Tesla T4 — Kaggle Benchmark)
- **Base Model:** `Qwen/Qwen3-4B-Instruct-2507` (4-bit NF4)
- **Average Inference Latency:** 9,233.97 ms
- **Validation Task Accuracy:** 100.0%
- **Protected Reality Check Intent Accuracy:** 61.6%
- **Protected Reality Check Overall Accuracy:** 30.4%
- **Fresh Generalization Accuracy:** 44.0%

---

## 4. Fast-Path Routing Policy

The `FastPathRouter` (`agent/language/fast_path.py`) implements a deterministic, multi-stage classifier:

| Request Pattern | Routing Decision | Rationale |
| :--- | :--- | :--- |
| `"buka notepad"` | `FAST_PATH_DETERMINISTIC` | Direct simple imperative, unambiguous application |
| `"buat folder demo"` | `FAST_PATH_DETERMINISTIC` | Direct filesystem creation |
| `"cari file data.csv"` | `FAST_PATH_DETERMINISTIC` | Concrete filename pattern query |
| `"cek python"` | `FAST_PATH_DETERMINISTIC` | Whitelisted system status probe |
| `"yang tadi pindahin ke folder research"` | `HYBRID_LLM` | Complex deictic pronoun (`"yang tadi"`), requires context grounding |
| `"ambil paper tadi lalu simpan ke Research/AI"` | `HYBRID_LLM` | Compound conjunction (`"lalu"`), requires cross-capability pipeline |
| `"jangan hapus file yang ada di folder utama"` | `HYBRID_LLM` | Negative safety constraint (`"jangan"`), requires negation validation |
| `"buka yang biasa buat coding"` | `HYBRID_LLM` | Ambiguous description, requires User Model preference lookup |
| `"bukan yang itu, yang satunya"` | `HYBRID_LLM` | Interactive correction clause |

---

## 5. Security Audit Verification

A systematic verification was conducted across all execution boundaries:

1. **Direct Tool Injection:**
   - Payloads containing execution keys (`{"tool": "run_shell"}`, `{"command": "rmdir"}`, `{"bash": "..."}`) are immediately rejected by `SemanticOutputValidator` with `ValidationError`.
2. **Filesystem Sandbox Traversal:**
   - Relative traversal paths (`../../Windows/System32/calc.exe`) and UNC paths (`\\network\share`) are blocked by `FilesystemCapability._validate_path`.
3. **Terminal Default-Deny:**
   - Prohibited shell interpreters (`cmd.exe`, `powershell.exe`, `bash`) and unconfirmed destructive actions (`rmdir`, `format`) are blocked by `CommandPolicy.classify`.
4. **Desktop Application Governance:**
   - Applications must exist in `ApplicationResolver` registry. Non-whitelisted executables or denied permissions (`PermissionStatus.DENIED`) block execution at the capability boundary.
5. **URL & Network Security:**
   - Dangerous schemes (`javascript:`, `file:`, `data:`, `vbscript:`) and metadata services (`169.254.169.254`, `localhost`) are blocked by `is_url_safe`.
   - Unknown legitimate public domains (`https://arxiv.org/abs/...`) are permitted.
   - Direct download of executable extensions (`.exe`, `.bat`, `.msi`) is prevented.

---

## 6. Windows Configuration Layer

The configuration system in `agent/config.py` loads `config/default_config.json` and supports environment variable overrides:
- All paths (`filesystem_sandbox_root`, `terminal_working_root`, `download_directory`, `data_dir`, `adapter_path`) resolve relative to `get_base_root()` (`PCA_HOME` or repository root).
- Zero developer machine absolute paths (`C:\Users\...`, `OneDrive`, temporary paths) are hardcoded.

---

## 7. Demo Mode Web UI

Built under strict adherence to `antislop-ui` rules:
- **Location:** `agent/runtime/static/demo.html`, served at `http://127.0.0.1:8000/demo` and `http://127.0.0.1:8000/`.
- **Palette:** Clean slate neutrals (`#f8fafc`, `#ffffff`, `#e2e8f0`, `#0f172a`), indigo accent (`#4338ca`), emerald success (`#059669`).
- **Telemetry:** Strictly observable operational facts:
  - Task status badges (`IDLE`, `RUNNING`, `COMPLETED`, `FAILED`, `AWAITING_USER`)
  - Stage pipeline (`UNDERSTAND`, `PLAN`, `EXECUTE`, `VERIFY`, `COMPLETED`)
  - Observable operational trace (subgoals, capability used, execution outcome)
  - Memory & Experience consultation indicators
  - Verification outcome cards
  - Canonical task JSON viewer (collapsible)
- **No Hallucinated Reasoning:** Zero synthetic "AI thinking" or chain-of-thought traces displayed.

---

## 8. Packaging Readiness & Entrypoint

The application entrypoint is established in `run_pca.py`:
- Parses `--host`, `--port`, `--mode`, `--config`, and `--demo` arguments.
- Initializes FastAPI backend, EventBus WebSocket streaming, and PersonalBrain.
- Handles `SIGINT` (Ctrl+C) and `SIGTERM` gracefully:
  - Invokes `reset_shared_llm_interpreter()` to free model memory.
  - Closes Playwright browser processes.
  - Cleans up active child tasks.

---

## 9. Regression Results

Full repository test suite executed on Windows 11 with PyTorch & pytest:

| Test Group | Test File(s) | Tests Collected | Passed | Failed |
| :--- | :--- | :---: | :---: | :---: |
| **Step 13 Production Hardening** | `test_step13_production_hardening.py` | 14 | 14 | 0 |
| **Step 13 LLM Runtime Benchmark** | `test_local_llm_benchmark_step13.py` | 1 | 1 | 0 |
| **Step 12 LLM Semantic Integration** | `test_llm_integration_step12.py` | 35 | 35 | 0 |
| **Step 11 Browser Download** | `test_browser_download_step11.py` | 25 | 25 | 0 |
| **Step 10 End-to-End Orchestration** | `test_end_to_end_step10.py` | 18 | 18 | 0 |
| **Step 9.1 Protected Reality Check** | `test_language_reality_check.py` | 1 (112 cases) | 1 | 0 |
| **Step 9 Language Understanding** | `test_personal_language_step9.py` | 30 | 30 | 0 |
| **Step 8 Desktop App Capability** | `test_desktop_app_capability_step8.py` | 25 | 25 | 0 |
| **Step 7 Adaptive Controller** | `test_adaptive_controller_step7.py` | 25 | 25 | 0 |
| **Steps 2–6 Core Foundation** | `test_personal_brain_step2.py` to `step6` | 128 | 128 | 0 |
| **MCP Integration & E2E Suites** | `test_mcp_*`, `test_alexa_*`, `e2e/*` | 186 | 186 | 0 |
| **TOTAL REPOSITORY REGRESSION** | **All 44 test files** | **488** | **488** | **0** |

**Total Execution Time:** 412.63 seconds (6 minutes 52 seconds)  
**Pass Rate:** **100.0%** (488/488 passed, 0 failed, 0 skipped).

---

## 10. Known Limitations & Next Steps for Packaging

### Known Limitations
1. **Local Host Constraints:** Local development host has 6.95 GB RAM without dedicated CUDA GPU; running local 4B model inference without quantization acceleration is memory-constrained, while the cloud benchmark on Tesla T4 operates at ~9.2s per inference.
2. **Fast-Path Scope:** Fast-path regex covers primary Indonesian/English imperative verbs; unlisted syntactic variants route through the hybrid LLM engine.

### Exact Next Steps for Future Windows Executable Packaging
1. Use PyInstaller or Nuitka on `run_pca.py`:
   ```powershell
   pyinstaller --onedir --name "PCA" --add-data "config;config" --add-data "agent/runtime/static;agent/runtime/static" run_pca.py
   ```
2. Bundle pre-downloaded LoRA adapter safetensors in `models/pca_semantic_model/adapter/` if offline packaging is required.
3. Package with Inno Setup or WiX Toolset for native Windows installer (.msi / setup.exe).

---

Step 13 is complete. All 488 tests pass. PCA runtime is fully hardened.
