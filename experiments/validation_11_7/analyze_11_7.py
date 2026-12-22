"""
Phase 11.7 Statistical Analysis & Reproducibility Synthesis Script
Strict adherence to PREREGISTERED_ANALYSIS.md:
- Unit of Analysis: Form (N = 10)
- Primary Comparison: V4 (FullASD) vs V0 (NoProbe)
- Secondary Comparisons: V4 vs V1, V2, V3
- Paired Wilcoxon Signed-Rank Test & Exact Permutation Test
- Clustered Bootstrap Resampling (B = 2,000)
- Reproducibility Tiers R0-R3
"""

import csv
import json
import itertools
from pathlib import Path
from typing import Dict, Any, List, Tuple
import numpy as np
import scipy.stats as stats
import matplotlib.pyplot as plt

BASE_DIR = Path(__file__).resolve().parent.parent.parent
VAL_DIR = BASE_DIR / "experiments" / "validation_11_7"
RUNS_DIR = VAL_DIR / "runs"
PLOTS_DIR = VAL_DIR / "plots"
PLOTS_DIR.mkdir(parents=True, exist_ok=True)

CSV_FILE = VAL_DIR / "validation_results.csv"

FORMS = [f"D{i}_01" for i in range(1, 11)]
VARIANTS = ["V0_NoProbe", "V1_RandomSafeProbe", "V2_SemanticProbe", "V3_EmpiricalEffectProbe", "V4_FullASD"]
SEEDS = [41, 42, 43]


def load_data() -> List[Dict[str, Any]]:
    if not CSV_FILE.exists():
        raise FileNotFoundError(f"{CSV_FILE} does not exist.")
    records = []
    with open(CSV_FILE, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            parsed = {}
            for k, v in row.items():
                if k in ["seed", "success", "completion_steps", "invalid_actions", "backtracking", 
                         "probe_count", "probe_cost", "discovered_edges", "confirmed_edges", 
                         "relevant_probe_count", "total_probe_candidates", "replanning_count"]:
                    parsed[k] = int(v) if v != "" else 0
                elif k in ["timestamp", "state_effect_precision", "state_effect_recall", 
                           "state_effect_f1", "restoration_success"]:
                    parsed[k] = float(v) if v != "" else 0.0
                else:
                    parsed[k] = v
            records.append(parsed)
    return records


def verify_experimental_counts(records: List[Dict[str, Any]]):
    print("=" * 80)
    print("VERIFYING EXPERIMENTAL RUN COUNTS")
    print("=" * 80)
    assert len(records) == 150, f"Expected 150 records, found {len(records)}"
    for v in VARIANTS:
        c = sum(1 for r in records if r["variant"] == v)
        assert c == 30, f"Variant {v}: expected 30, found {c}"
    for s in SEEDS:
        c = sum(1 for r in records if r["seed"] == s)
        assert c == 50, f"Seed {s}: expected 50, found {c}"
    for f in FORMS:
        c = sum(1 for r in records if r["form_id"] == f)
        assert c == 15, f"Form {f}: expected 15, found {c}"
    print("[PASS] Exactly 150 trials verified: 10 forms x 5 variants x 3 seeds.")


def compute_form_level_aggregates(records: List[Dict[str, Any]]) -> Dict[str, Dict[str, Dict[str, Any]]]:
    """
    Returns nested dict: form_id -> variant -> aggregate metrics
    """
    aggregates = {f: {v: {} for v in VARIANTS} for f in FORMS}

    for f in FORMS:
        for v in VARIANTS:
            runs = [r for r in records if r["form_id"] == f and r["variant"] == v]
            assert len(runs) == 3, f"Form {f} Variant {v} has {len(runs)} runs, expected 3"

            successes = [r["success"] for r in runs]
            steps = [r["completion_steps"] for r in runs]
            probes = [r["probe_count"] for r in runs]
            f1s = [r["state_effect_f1"] for r in runs]
            precisions = [r["state_effect_precision"] for r in runs]
            recalls = [r["state_effect_recall"] for r in runs]
            invalid = [r["invalid_actions"] for r in runs]

            tsr = float(np.mean(successes))
            succ_count = sum(successes)
            if succ_count == 3:
                tier = "R3"
            elif succ_count == 2:
                tier = "R2"
            elif succ_count == 1:
                tier = "R1"
            else:
                tier = "R0"

            aggregates[f][v] = {
                "tsr": tsr,
                "success_count": succ_count,
                "tier": tier,
                "seeds_success": {r["seed"]: r["success"] for r in runs},
                "avg_steps": float(np.mean(steps)),
                "avg_probes": float(np.mean(probes)),
                "avg_f1": float(np.mean(f1s)),
                "avg_precision": float(np.mean(precisions)),
                "avg_recall": float(np.mean(recalls)),
                "avg_invalid": float(np.mean(invalid)),
            }
    return aggregates


def compute_exact_permutation_p_value(diffs: np.ndarray) -> float:
    """
    Computes exact two-tailed paired permutation p-value for N=10 differences.
    There are 2^10 = 1024 equally likely sign assignments under H0: symmetric about 0.
    """
    non_zero = diffs[diffs != 0]
    if len(non_zero) == 0:
        return 1.0
    n = len(diffs)
    obs_stat = abs(np.mean(diffs))

    count = 0
    total = 2 ** n
    for signs in itertools.product([-1, 1], repeat=n):
        perm_mean = abs(np.mean(np.array(signs) * diffs))
        if perm_mean >= obs_stat - 1e-12:
            count += 1
    return count / total


def clustered_bootstrap_ci(form_data_v4: List[float], form_data_base: List[float], n_resamples: int = 2000, seed: int = 42) -> Tuple[float, float, float]:
    """
    Resamples forms (clusters) with replacement B=2000 times.
    Returns (mean_diff, ci_lower, ci_upper).
    """
    rng = np.random.RandomState(seed)
    diffs = np.array(form_data_v4) - np.array(form_data_base)
    n = len(diffs)
    boot_means = []
    for _ in range(n_resamples):
        idx = rng.choice(n, size=n, replace=True)
        boot_means.append(np.mean(diffs[idx]))
    boot_means = np.sort(boot_means)
    ci_lower = float(np.percentile(boot_means, 2.5))
    ci_upper = float(np.percentile(boot_means, 97.5))
    return float(np.mean(diffs)), ci_lower, ci_upper


def run_statistical_analysis(aggregates: Dict[str, Dict[str, Dict[str, Any]]]) -> Dict[str, Any]:
    v4_tsrs = np.array([aggregates[f]["V4_FullASD"]["tsr"] for f in FORMS])
    v4_steps = np.array([aggregates[f]["V4_FullASD"]["avg_steps"] for f in FORMS])
    v4_probes = np.array([aggregates[f]["V4_FullASD"]["avg_probes"] for f in FORMS])
    v4_f1 = np.array([aggregates[f]["V4_FullASD"]["avg_f1"] for f in FORMS])

    results = {}

    for base in ["V0_NoProbe", "V1_RandomSafeProbe", "V2_SemanticProbe", "V3_EmpiricalEffectProbe"]:
        base_tsrs = np.array([aggregates[f][base]["tsr"] for f in FORMS])
        diff_tsr = v4_tsrs - base_tsrs

        # Paired Wilcoxon
        try:
            # Handle all zero diffs or zero_method
            w_stat, w_pval = stats.wilcoxon(v4_tsrs, base_tsrs, alternative="two-sided")
        except Exception:
            w_stat, w_pval = 0.0, 1.0

        # Exact Permutation Test
        perm_pval = compute_exact_permutation_p_value(diff_tsr)

        # Clustered Bootstrap CI
        mean_diff, ci_low, ci_high = clustered_bootstrap_ci(list(v4_tsrs), list(base_tsrs))

        results[base] = {
            "v4_mean_tsr": float(np.mean(v4_tsrs)),
            "base_mean_tsr": float(np.mean(base_tsrs)),
            "mean_tsr_diff": mean_diff,
            "tsr_ci_95": (ci_low, ci_high),
            "wilcoxon_stat": float(w_stat),
            "wilcoxon_p": float(w_pval),
            "permutation_p": float(perm_pval),
            "form_differences": list(diff_tsr),
        }

    return results


def analyze_trajectories(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Compares action sequences across seeds 41, 42, 43 for each form and variant.
    """
    trajectory_analysis = {}
    for f in FORMS:
        trajectory_analysis[f] = {}
        for v in VARIANTS:
            runs_by_seed = {}
            for s in SEEDS:
                # Find matching trial
                matching = [r for r in records if r["form_id"] == f and r["variant"] == v and r["seed"] == s]
                assert len(matching) == 1
                t_id = matching[0]["trial_id"]
                run_file = RUNS_DIR / f"{t_id}.json"
                if run_file.exists():
                    data = json.loads(run_file.read_text(encoding="utf-8"))
                    events = data.get("history", [])
                    actions = []
                    for e in events:
                        if "action" in e and isinstance(e["action"], dict):
                            act = e["action"]
                            actions.append((act.get("type"), act.get("target"), str(act.get("value"))))
                    runs_by_seed[s] = actions
                else:
                    runs_by_seed[s] = []

            # Compare sequences
            s41 = runs_by_seed.get(41, [])
            s42 = runs_by_seed.get(42, [])
            s43 = runs_by_seed.get(43, [])

            match_41_42 = (s41 == s42)
            match_41_43 = (s41 == s43)
            match_42_43 = (s42 == s43)
            all_match = match_41_42 and match_41_43

            trajectory_analysis[f][v] = {
                "all_identical": all_match,
                "step_counts": {41: len(s41), 42: len(s42), 43: len(s43)},
                "s41_preview": [f"{a[0]}:{a[1]}" for a in s41[:5]],
                "divergence_notes": "Identical trajectories across seeds" if all_match else "Trajectories diverge across seeds"
            }
    return trajectory_analysis


def generate_reproducibility_matrix(aggregates: Dict[str, Dict[str, Dict[str, Any]]]):
    out_csv = VAL_DIR / "reproducibility_matrix.csv"
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Form_ID", "Variant", "Seed_41", "Seed_42", "Seed_43", "Success_Count", "Form_TSR", "Tier", "Avg_Steps", "Avg_Probes", "Avg_F1"])
        for form_id in FORMS:
            for variant in VARIANTS:
                agg = aggregates[form_id][variant]
                s = agg["seeds_success"]
                writer.writerow([
                    form_id,
                    variant,
                    s.get(41, 0),
                    s.get(42, 0),
                    s.get(43, 0),
                    agg["success_count"],
                    f"{agg['tsr']:.3f}",
                    agg["tier"],
                    f"{agg['avg_steps']:.1f}",
                    f"{agg['avg_probes']:.1f}",
                    f"{agg['avg_f1']:.3f}",
                ])
    print(f"Saved {out_csv}")


def generate_plots(aggregates: Dict[str, Dict[str, Dict[str, Any]]], stats_results: Dict[str, Any]):
    plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
    
    # Plot 1: Mean TSR by Variant with 95% Bootstrap CI
    fig, ax = plt.subplots(figsize=(9, 5))
    variants_clean = ["V0 NoProbe", "V1 RandomProbe", "V2 SemanticProbe", "V3 EffectProbe", "V4 FullASD"]
    means = []
    cis_low = []
    cis_high = []
    
    for v in VARIANTS:
        tsrs = [aggregates[f][v]["tsr"] for f in FORMS]
        m = float(np.mean(tsrs))
        means.append(m)
        _, l, h = clustered_bootstrap_ci(tsrs, [0]*len(tsrs))
        cis_low.append(m - l)
        cis_high.append(h - m)

    x = np.arange(len(variants_clean))
    bars = ax.bar(x, means, yerr=[cis_low, cis_high], capsize=5, color=["#94a3b8", "#cbd5e1", "#94a3b8", "#64748b", "#2563eb"], edgecolor="#1e293b", linewidth=1.2)
    ax.set_xticks(x)
    ax.set_xticklabels(variants_clean, fontsize=10, fontweight="bold")
    ax.set_ylabel("Form-Level Task Success Rate (TSR)", fontsize=11, fontweight="bold")
    ax.set_title("Form-Level Task Success Rate Across Mechanism Variants (N=10 Forms, 95% Clustered CI)", fontsize=12, fontweight="bold", pad=12)
    ax.set_ylim(0, 1.05)
    
    for bar in bars:
        yval = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2.0, yval + 0.03, f"{yval*100:.1f}%", ha='center', va='bottom', fontsize=10, fontweight="bold")

    plt.tight_layout()
    plt.savefig(PLOTS_DIR / "plot1_form_tsr_comparison.png", dpi=300)
    plt.close()

    # Plot 2: Form-Level Breakdown Heatmap / Table
    fig, ax = plt.subplots(figsize=(10, 6))
    grid = np.zeros((len(FORMS), len(VARIANTS)))
    for i, f in enumerate(FORMS):
        for j, v in enumerate(VARIANTS):
            grid[i, j] = aggregates[f][v]["tsr"]

    cax = ax.imshow(grid, cmap="Blues", vmin=0, vmax=1.0, aspect="auto")
    ax.set_xticks(np.arange(len(VARIANTS)))
    ax.set_yticks(np.arange(len(FORMS)))
    ax.set_xticklabels(variants_clean, fontsize=10, fontweight="bold")
    ax.set_yticklabels(FORMS, fontsize=10, fontweight="bold")
    ax.set_title("Task Success Rate Matrix Across All 10 Forms and 5 Variants", fontsize=12, fontweight="bold", pad=12)

    for i in range(len(FORMS)):
        for j in range(len(VARIANTS)):
            val = grid[i, j]
            text = f"{val*100:.0f}%"
            ax.text(j, i, text, ha="center", va="center", color="white" if val > 0.5 else "black", fontweight="bold")

    fig.colorbar(cax, ax=ax, label="Form TSR")
    plt.tight_layout()
    plt.savefig(PLOTS_DIR / "plot2_form_breakdown_matrix.png", dpi=300)
    plt.close()

    # Plot 3: FullASD Reproducibility Tier Distribution
    fig, ax = plt.subplots(figsize=(6, 5))
    v4_tiers = [aggregates[f]["V4_FullASD"]["tier"] for f in FORMS]
    tier_counts = {"R3 (100%)": v4_tiers.count("R3"), "R2 (66.7%)": v4_tiers.count("R2"), "R1 (33.3%)": v4_tiers.count("R1"), "R0 (0%)": v4_tiers.count("R0")}
    
    colors = ["#16a34a", "#65a30d", "#eab308", "#dc2626"]
    bars = ax.bar(list(tier_counts.keys()), list(tier_counts.values()), color=colors, edgecolor="#1e293b", linewidth=1.2)
    ax.set_ylabel("Number of Forms (out of 10)", fontsize=11, fontweight="bold")
    ax.set_title("FullASD Reproducibility Tier Distribution Across 10 Forms", fontsize=12, fontweight="bold", pad=12)
    ax.set_ylim(0, 11)

    for bar in bars:
        yval = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2.0, yval + 0.2, f"{int(yval)} forms", ha='center', va='bottom', fontsize=10, fontweight="bold")

    plt.tight_layout()
    plt.savefig(PLOTS_DIR / "plot3_reproducibility_tiers.png", dpi=300)
    plt.close()
    print("Saved plots to", PLOTS_DIR)


def main():
    records = load_data()
    verify_experimental_counts(records)
    aggregates = compute_form_level_aggregates(records)
    stats_results = run_statistical_analysis(aggregates)
    trajectories = analyze_trajectories(records)

    generate_reproducibility_matrix(aggregates)
    generate_plots(aggregates, stats_results)

    # Save summary stats JSON
    summary_data = {
        "aggregates": aggregates,
        "statistical_tests": stats_results,
        "trajectories": trajectories,
    }
    (VAL_DIR / "analysis_summary.json").write_text(json.dumps(summary_data, indent=2), encoding="utf-8")
    print("Saved analysis summary to", VAL_DIR / "analysis_summary.json")


if __name__ == "__main__":
    main()
