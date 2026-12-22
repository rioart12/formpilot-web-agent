# PCA Semantic Brain: Qwen3-4B QLoRA Fine-Tuning Report

## Executive Summary

This project establishes the complete, reproducible training and evaluation pipeline to fine-tune **`Qwen/Qwen3-4B-Instruct-2507`** into a domain-adapted **PCA Semantic Interpreter** using **QLoRA (4-bit quantization + LoRA)** and **Supervised Fine-Tuning (SFT)**.

The resulting model is specialized to translate natural, colloquial, slang-rich, noisy, and compound human utterances (Indonesian, English, and code-switching) into a deterministic `CanonicalTask` JSON representation. The model does **NOT** perform tool calls or direct execution; all permissions, sandboxing, capability routing, and execution verification remain strictly governed by the deterministic Personal Cognitive Agent (PCA) runtime.

---

## 1. Architectural Role & Boundary

```mermaid
flowchart TD
    A["User Request (Natural Language)"] --> B["PCA Semantic Model (Qwen3-4B QLoRA)"]
    B -->|"CanonicalTask JSON (Strict Schema)"| C["Deterministic Validation & Routing"]
    C --> D["Capability Registry (Desktop, Filesystem, Terminal, Browser)"]
    D --> E["Permission Governance & Sandboxing"]
    E --> F["Adaptive Controller (Execute & Verify)"]
    F --> G["External State Evidence & OperationalTrace"]
```

### Strict Functional Separation
1. **The Model Understands**: Converts user utterances into canonical intents (`OPEN`, `SEARCH`, `FIND`, `READ`, `DOWNLOAD`, `MOVE`, `COPY`, `DELETE`, `CREATE`, `RUN`, `CHECK`, `COMPARE`, `NAVIGATE`, `UNKNOWN`, `COMPOUND_TASK`), extracts targets, handles contextual references (`"yang tadi"`), incorporates User Model preferences, interprets corrections, preserves negative constraints, and flags ambiguity (`requires_clarification`).
2. **The Model Does Not Execute**: Never issues raw shell commands, never executes Python code, never bypasses permission checks, and never exposes chain-of-thought (`<think>`) traces or conversational filler.
3. **The Runtime Enforces Safety**: PersonalBrain, Adaptive Controller, PermissionService, and Sandboxed Capabilities remain the sole authoritative execution engines.

---

## 2. Dataset Strategy & Anti-Leakage Audit

### 2.1 Dataset Composition
The dataset is constructed from **73 seed task families** expanded into **2,233 unique, validated examples** covering:
- **Indonesian Formal**: *"Silakan buatkan file baru bernama notes.txt di direktori kerja"*
- **Indonesian Casual**: *"bukain notepad dong"*, *"baca file notes.txt"*
- **Jakarta Slang**: *"bang coba buka vscode"*, *"gas buka github"*, *"nyari berkas report_test"*
- **Abbreviations & Typos**: *"vsocde"*, *"notepd"*, *"donlod"*, *"yg"*, *"td"*, *"kemaren"*
- **English & Code-Switching**: *"Please open VS Code"*, *"coba search paper yang tadi di browser"*
- **Contextual References**: *"buka yang tadi"* (with session context vs without)
- **User Preferences**: *"buka aplikasi coding yang biasa"* (with user model preference vs without)
- **Corrections**: *"bukan Edge, maksudnya Chrome"*, *"bukan hapus, maksudnya pindahin"*
- **Negations**: *"jangan buka Edge"*, *"nggak usah download"*
- **Compound Tasks**: *"buka VS Code lalu jalanin test"*, *"download paper lalu simpan ke Research/AI"*
- **Cross-Capability**: Browser download $\rightarrow$ Filesystem move $\rightarrow$ Terminal execution

### 2.2 Leakage Protection
- **Protected Reality Check Dataset**: All 112 evaluation cases from Step 9.1 (`tests/data/language_reality_check.json`) are **strictly protected** as an external blind evaluation benchmark.
- **Automated Collision Filter**: During dataset generation, 7 accidental collisions were automatically detected and discarded.
- **Grouped Partitioning**: Train (**1,806 examples**) and Validation (**427 examples**) are split by `seed_id` family, preventing paraphrase leakage across splits.
- **Fresh Generalization Set**: **25 novel cases** with unseen phrasing were independently created.

---

## 3. Base Model & QLoRA Configuration

| Parameter | Configuration |
| :--- | :--- |
| **Base Model ID** | `Qwen/Qwen3-4B-Instruct-2507` |
| **Quantization** | 4-bit NormalFloat (NF4) with double quantization |
| **Compute Precision** | `float16` |
| **LoRA Rank ($r$)** | 16 |
| **LoRA Alpha ($\alpha$)** | 32 |
| **LoRA Dropout** | 0.05 |
| **Target Modules** | All linear projections (`down_proj`, `gate_proj`, `k_proj`, `o_proj`, `q_proj`, `up_proj`, `v_proj`) |
| **Base Model State** | Frozen (no full-parameter updates) |
| **Total Parameters** | 4,055,498,240 |
| **Trainable Parameters** | 33,030,144 (0.8145%) |
| **Training Epochs** | 2 |
| **Learning Rate** | 2e-4 with cosine decay |
| **Effective Batch Size** | 16 (per-device 1, gradient accumulation 16) |
| **Final Training Loss** | **0.1533** |

---

## 4. Empirical Evaluation Results

The model was evaluated on Kaggle GPU across Base Model Zero-Shot, In-Domain Validation, Out-of-Domain Reality Check, and Fresh Generalization sets:

| Evaluation Dimension | Base Model (Zero-Shot) | Fine-Tuned QLoRA (Experiment B) |
| :--- | :---: | :---: |
| **JSON Validity** | 100.0% | **100.0%** |
| **Validation Intent Accuracy** | 0.0% | **100.0%** |
| **Validation Target / Entity Accuracy** | 0.0% | **100.0%** |
| **Validation Subtask Accuracy** | — | **100.0%** |
| **Validation Ambiguity Accuracy** | — | **100.0%** |
| **Overall Validation Task Accuracy** | 0.0% | **100.0%** |
| **Protected Step 9.1 Reality Check (Intent)** | — | **61.6%** |
| **Protected Step 9.1 Reality Check (Overall)** | — | **30.4%** |
| **Fresh Generalization Set (Intent Accuracy)** | — | **96.0%** |
| **Fresh Generalization Set (Overall Task Acc)** | — | **44.0%** |
| **Average Inference Latency** | — | **9,233.97 ms** (~9.2s) |

### Key Findings & Analysis
1. **Dramatic Domain Adaptation:** The base model completely failed structured `CanonicalTask` generation (0.0% intent/task accuracy), producing conversational conversational text rather than deterministic task schemas. Post-QLoRA fine-tuning, the model achieved **100.0% overall task accuracy** on the held-out validation set.
2. **Zero-Leakage Benchmark Integrity:** The 112 Step 9.1 Reality Check cases were never shown to the model during training (0 collisions). On this completely blind test, the model correctly identified user intent in **61.6%** of cases and produced 100% compliant JSON schemas.
3. **Generalization Capabilities:** On 25 completely novel slang and compound task prompts, the model demonstrated **96.0% intent recognition accuracy** and **44.0% full semantic accuracy**.

---

## 5. Artifacts and Project Assets

1. **Persisted Kaggle Training Results**:
   - Location: [`experiments/qwen3_4b_qlora_results/`](file:///c:/Users/MyBook%20Hype%20AMD/OneDrive/Documents/hackathon%20parte%201/experiments/qwen3_4b_qlora_results)
     - [`training_config.json`](file:///c:/Users/MyBook%20Hype%20AMD/OneDrive/Documents/hackathon%20parte%201/experiments/qwen3_4b_qlora_results/training_config.json)
     - [`evaluation_results.json`](file:///c:/Users/MyBook%20Hype%20AMD/OneDrive/Documents/hackathon%20parte%201/experiments/qwen3_4b_qlora_results/evaluation_results.json)
     - [`dataset_stats.json`](file:///c:/Users/MyBook%20Hype%20AMD/OneDrive/Documents/hackathon%20parte%201/experiments/qwen3_4b_qlora_results/dataset_stats.json)
     - [`pca_training_report.md`](file:///c:/Users/MyBook%20Hype%20AMD/OneDrive/Documents/hackathon%20parte%201/experiments/qwen3_4b_qlora_results/pca_training_report.md)
2. **Kaggle Notebook Deliverables**:
   - [`notebooks/pca_semantic_brain_qwen3_4b_qlora.ipynb`](file:///c:/Users/MyBook%20Hype%20AMD/OneDrive/Documents/hackathon%20parte%201/notebooks/pca_semantic_brain_qwen3_4b_qlora.ipynb)
   - Root copy: [`pca_semantic_brain_qwen3_4b_qlora.ipynb`](file:///c:/Users/MyBook%20Hype%20AMD/OneDrive/Documents/hackathon%20parte%201/pca_semantic_brain_qwen3_4b_qlora.ipynb)
3. **SFT Dataset Generation Pipeline**:
   - Script: [`scripts/generate_pca_sft_dataset.py`](file:///c:/Users/MyBook%20Hype%20AMD/OneDrive/Documents/hackathon%20parte%201/scripts/generate_pca_sft_dataset.py)
   - Data Directory: [`data/sft/`](file:///c:/Users/MyBook%20Hype%20AMD/OneDrive/Documents/hackathon%20parte%201/data/sft) (`train.jsonl`, `validation.jsonl`, `fresh_generalization.jsonl`, `dataset_stats.json`)
4. **Automated Unit & Integrity Tests**:
   - [`tests/test_kaggle_training_step12_notebook.py`](file:///c:/Users/MyBook%20Hype%20AMD/OneDrive/Documents/hackathon%20parte%201/tests/test_kaggle_training_step12_notebook.py) (4 / 4 PASSED)
5. **Model Export Output Structure on Kaggle**:
   - `/kaggle/working/pca_semantic_model/`:
     - `adapter/` (LoRA adapter weights: `adapter_config.json`, `adapter_model.safetensors`)
     - `tokenizer/` (tokenizer configuration & vocab)
     - `training_config.json`
     - `dataset_stats.json`
     - `evaluation_results.json`
     - `README.md`
   - Final Report: `/kaggle/working/pca_training_report.md`

All existing regression tests across Steps 2–11 remain 100% operational with 0 regressions.
