# PCA Local Runtime Benchmark (Step 13)

**Generated:** 2026-10-06 20:44:26  
**Platform:** win32 | Python 3.10.1  
**Hardware:** 8 CPU cores, 6.95 GB RAM, CUDA: False

---

## 1. Deterministic Fast-Path Baseline
- **Cold Load Latency:** 0.454 ms
- **Warm Average Latency:** 0.291 ms
- **Median Latency:** 0.271 ms
- **p95 Latency:** 0.496 ms
- **JSON Validity Rate:** 100.0%
- **Semantic Success Rate:** 80.0%

---

## 2. Local LLM Semantic Interpreter Benchmark
- **Status:** `environment-unavailable`

> **Notice:** Adapter weights not present locally in models/pca_semantic_model/adapter; local host is CPU-only (no CUDA device, 6.9GB RAM). Kaggle cloud training & inference evaluation results preserved in experiments/qwen3_4b_qlora_results/evaluation_results.json.

### Cloud Reference Performance (NVIDIA Tesla T4 - Kaggle Benchmark):
- **Base Model:** `Qwen/Qwen3-4B-Instruct-2507`
- **Quantization:** `4-bit NF4`
- **Average Inference Latency:** `9233.97 ms`
- **Validation JSON Validity:** `100.0%`
- **Validation Task Accuracy:** `100.0%`
- **Protected Reality Check Overall Accuracy:** `30.4%`
- **Fresh Generalization Accuracy:** `44.0%`
