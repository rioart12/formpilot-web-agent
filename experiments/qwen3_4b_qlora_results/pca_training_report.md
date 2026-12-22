# PCA Semantic Brain Training Report

## 1. Model
- **Base Model:** Qwen/Qwen3-4B-Instruct-2507
- **Quantization:** 4-bit NormalFloat (NF4) with double quantization
- **PEFT / LoRA Configuration:** Rank 16, Alpha 32, Dropout 0.05
- **Target Modules:** down_proj, gate_proj, k_proj, o_proj, q_proj, up_proj, v_proj
- **Trainable Parameters:** 33,030,144 (0.8145%)

## 2. Dataset
- **Total Training Examples:** 1806
- **Validation Examples:** 427
- **Fresh Generalization Set:** 25
- **Protected Step 9.1 Reality Check Set:** 112 (0 leakage)

## 3. Training
- **Epochs:** 2
- **Learning Rate:** 2e-4 with cosine decay
- **Batch Size:** 1 per device (effective 16 with gradient accumulation 16)
- **Precision:** float16
- **Final Training Loss:** 0.1533

## 4. Base vs Fine-Tuned Performance

| Metric | Base Model (Zero-Shot) | Fine-Tuned (QLoRA) |
| :--- | :---: | :---: |
| **JSON Validity** | 100.0% | 100.0% |
| **Intent Accuracy** | 0.0% | 100.0% |
| **Target Accuracy** | 0.0% | 100.0% |
| **Ambiguity Accuracy** | — | 100.0% |
| **Subtask Accuracy** | — | 100.0% |
| **Overall Task Accuracy** | 0.0% | 100.0% |

## 5. Protected Step 9.1 Reality Check
- **Total Cases:** 112
- **Intent Accuracy:** 61.6%
- **Overall Structured Accuracy:** 30.4%

## 6. Fresh Generalization Performance
- **Intent Accuracy:** 96.0%
- **Overall Structured Accuracy:** 44.0%

## 7. Efficiency
- **Trainable Parameter Ratio:** 0.8145%
- **Average Inference Latency:** 9233.97 ms per request

## 8. Architectural Integrity
The model performs semantic interpretation only. Deterministic execution, sandboxing, permissions, and verification remain strictly managed by the PCA runtime.

## 9. Export Path
Exported to `/kaggle/working/pca_semantic_model`.
