"""
tests/test_kaggle_training_step12_notebook.py

Unit and integration tests for the PCA Semantic Brain Kaggle training notebook
and SFT dataset pipeline.
"""

import json
from pathlib import Path
import pytest


REPO_ROOT = Path(__file__).resolve().parent.parent


def test_notebook_json_validity():
    """Verify that the Kaggle training notebook is valid JSON with expected structure."""
    nb_path = REPO_ROOT / "notebooks" / "pca_semantic_brain_qwen3_4b_qlora.ipynb"
    root_nb_path = REPO_ROOT / "pca_semantic_brain_qwen3_4b_qlora.ipynb"

    assert nb_path.exists(), "Notebook in notebooks/ must exist"
    assert root_nb_path.exists(), "Notebook in repo root must exist"

    with open(nb_path, "r", encoding="utf-8") as f:
        nb = json.load(f)

    assert "cells" in nb
    assert len(nb["cells"]) >= 20, "Notebook should have at least 20 cells"
    
    code_cells = [c for c in nb["cells"] if c["cell_type"] == "code"]
    md_cells = [c for c in nb["cells"] if c["cell_type"] == "markdown"]

    assert len(code_cells) >= 10, "Notebook must contain multiple code cells"
    assert len(md_cells) >= 10, "Notebook must contain multiple markdown documentation cells"


def test_notebook_contains_required_model_and_configs():
    """Verify that the exact required model ID and QLoRA configs are present in the notebook."""
    nb_path = REPO_ROOT / "notebooks" / "pca_semantic_brain_qwen3_4b_qlora.ipynb"
    with open(nb_path, "r", encoding="utf-8") as f:
        nb = json.load(f)

    all_code = "".join("".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code")

    # Target model
    assert "Qwen/Qwen3-4B-Instruct-2507" in all_code, "Base model must be Qwen/Qwen3-4B-Instruct-2507"

    # QLoRA configuration
    assert "BitsAndBytesConfig" in all_code, "Must use BitsAndBytesConfig for 4-bit quantization"
    assert "LoraConfig" in all_code, "Must configure LoRA"
    assert "r=16" in all_code or "r = 16" in all_code, "LoRA rank must be 16"
    assert "lora_alpha=32" in all_code or "lora_alpha = 32" in all_code, "LoRA alpha must be 32"

    # Evaluation and export paths
    assert "/kaggle/working/pca_semantic_model" in all_code, "Export directory must be /kaggle/working/pca_semantic_model"
    assert "/kaggle/working/pca_training_report.md" in all_code, "Report path must be /kaggle/working/pca_training_report.md"


def test_dataset_files_and_schema():
    """Verify that generated SFT dataset files exist and conform to the canonical schema."""
    data_dir = REPO_ROOT / "data" / "sft"
    assert (data_dir / "train.jsonl").exists(), "train.jsonl must exist"
    assert (data_dir / "validation.jsonl").exists(), "validation.jsonl must exist"
    assert (data_dir / "fresh_generalization.jsonl").exists(), "fresh_generalization.jsonl must exist"
    assert (data_dir / "dataset_stats.json").exists(), "dataset_stats.json must exist"

    with open(data_dir / "dataset_stats.json", "r", encoding="utf-8") as f:
        stats = json.load(f)

    assert stats["total_records"] >= 2000, "Dataset must have at least 2,000 records"
    assert stats["train_count"] > 1000
    assert stats["validation_count"] > 200
    assert stats["fresh_generalization_count"] >= 20

    # Read and inspect train sample records
    canonical_intents = {
        "OPEN", "SEARCH", "FIND", "READ", "DOWNLOAD", "MOVE", "COPY",
        "DELETE", "CREATE", "RUN", "CHECK", "COMPARE", "NAVIGATE",
        "UNKNOWN", "COMPOUND_TASK"
    }

    with open(data_dir / "train.jsonl", "r", encoding="utf-8") as f:
        for idx, line in enumerate(f):
            if idx > 100:  # Sample check first 100 records
                break
            record = json.loads(line)
            assert "id" in record
            assert "input" in record
            assert "output" in record
            out = record["output"]
            assert out["intent"] in canonical_intents
            assert isinstance(out["requires_clarification"], bool)
            assert "capability_hint" in out


def test_zero_leakage_from_reality_check():
    """Verify 0 overlap between the 112 Step 9.1 Reality Check cases and the SFT dataset."""
    rc_path = REPO_ROOT / "tests" / "data" / "language_reality_check.json"
    if not rc_path.exists():
        pytest.skip("Reality check data file not found")

    with open(rc_path, "r", encoding="utf-8") as f:
        rc_cases = json.load(f)
    rc_inputs = {c["input"].strip().lower() for c in rc_cases}

    train_path = REPO_ROOT / "data" / "sft" / "train.jsonl"
    val_path = REPO_ROOT / "data" / "sft" / "validation.jsonl"

    for path in [train_path, val_path]:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                rec = json.loads(line)
                inp = rec["input"].strip().lower()
                assert inp not in rc_inputs, f"LEAKAGE DETECTED: '{inp}' matches protected Reality Check case!"
