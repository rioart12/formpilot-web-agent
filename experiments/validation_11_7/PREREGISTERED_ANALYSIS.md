# PRE-REGISTERED STATISTICAL ANALYSIS PLAN (PHASE 11.7)

**Date:** 2026-09-21  
**Protocol Version:** 11.7.0_frozen  
**Auditor:** Adversarial Experimental Reviewer  
**Status:** Pre-registered BEFORE analyzing experimental data  

---

## 1. Experimental Design & Matrix

* **Benchmark Forms ($N = 10$):** `D1_01`, `D2_01`, `D3_01`, `D4_01`, `D5_01`, `D6_01`, `D7_01`, `D8_01`, `D9_01`, `D10_01`.
* **Mechanism Variants ($K = 5$):**
  1. `V0_NoProbe`: Reactive execution from user profile.
  2. `V1_RandomSafeProbe`: Safe random exploration with verified state restoration, no graph.
  3. `V2_SemanticProbe`: Semantic prior hypotheses without empirical browser confirmation.
  4. `V3_EmpiricalEffectProbe`: Uniform safe probing with state-delta verification, no prior guidance.
  5. `V4_FullASD`: Closed-loop discovery (prior + risk-aware probing + empirical graph + replanning).
* **Deterministic Seeds ($S = 3$):** `41`, `42`, `43`.
* **Total Trials:** $10 \text{ forms} \times 5 \text{ variants} \times 3 \text{ seeds} = 150 \text{ trials}$.

---

## 2. Pre-Registered Outcomes

### Primary Outcome
* **Task Success Rate (TSR):** Binary completion indicator ($y \in \{0, 1\}$) verified by client-side browser DOM confirmation banner without error indicators.

### Secondary Outcomes
* **Completion Steps:** Number of physical browser interactions executed until termination.
* **Invalid Action Rate (IAR):** Ratio of rejected/illegal actions intercepted by SafetyGuard over total steps.
* **Backtracking Count:** Number of exploratory action reversals.
* **Probe Count / Probe Cost:** Number of exploratory actions executed during discovery phase.
* **State-Effect Precision:** Proportion of discovered dependency edges that match ground-truth dependencies.
* **State-Effect Recall:** Proportion of ground-truth dependencies discovered by the agent.
* **State-Effect F1 Score:** Harmonic mean of State-Effect Precision and Recall.
* **Relevant Probe Rate:** Ratio of probes targeting latent prerequisite fields over total probes.
* **Restoration Success Rate:** Ratio of verified state restorations over total probes.

---

## 3. Unit of Analysis & Statistical Framework

### Non-Independence Declaration
The 150 trials do **NOT** constitute 150 independent statistical observations. Multiple seeds executed on the same HTML form share common structural, grammatical, and DOM features.

Therefore, the **FORM ($N = 10$) is the primary repeated unit of analysis**.

### Form-Level Metric Aggregation
For each form $f \in \{1, \dots, 10\}$ and variant $v$:
$$\text{TSR}_{f, v} = \frac{1}{3} \sum_{s \in \{41, 42, 43\}} y_{f, v, s} \in \left\{0, \frac{1}{3}, \frac{2}{3}, 1\right\}$$
$$\overline{\text{Steps}}_{f, v} = \frac{1}{3} \sum_{s \in \{41, 42, 43\}} \text{Steps}_{f, v, s}$$

### Primary Hypothesis & Comparison
* **Comparison:** $V_4 \text{ (FullASD)}$ vs $V_0 \text{ (NoProbe)}$.
* **Paired Difference:** $D_f = \text{TSR}_{f, V4} - \text{TSR}_{f, V0}$.
* **Hypothesis:**
  $$H_0: \mathbb{E}[D_f] \le 0 \quad \text{vs} \quad H_1: \mathbb{E}[D_f] > 0$$
* **Primary Statistical Test:** Paired Wilcoxon signed-rank test (two-tailed, $\alpha = 0.05$) across $N=10$ paired form differences, complemented by an exact paired permutation test.

### Secondary Comparisons
Paired form-level comparisons of $V_4$ against $V_1, V_2, V_3$:
1. $V_4$ vs $V_1 \text{ (RandomSafeProbe)}$
2. $V_4$ vs $V_2 \text{ (SemanticProbe)}$
3. $V_4$ vs $V_3 \text{ (EmpiricalEffectProbe)}$
Family-wise error rate across the three secondary comparisons will be controlled using the Holm-Bonferroni correction.

### Clustered Bootstrap Procedure
To estimate effect size uncertainty without distributional assumptions:
1. Resample with replacement $B = 2,000$ clusters of forms from $\{1, \dots, 10\}$.
2. For each resampled cluster, compute mean paired TSR difference $\overline{D}^*$ and mean step difference.
3. Compute the 95% Percentile Bootstrap Confidence Interval: $[D^*_{2.5\%}, D^*_{97.5\%}]$.

---

## 4. Reproducibility Classification Tiers

For each form $f$, $V_4$ performance across the 3 seeds is classified:
* **Tier R3 (Fully Reproducible):** Success on 3 of 3 seeds (100% form TSR).
* **Tier R2 (Mostly Reproducible):** Success on 2 of 3 seeds (66.7% form TSR).
* **Tier R1 (Unstable):** Success on 1 of 3 seeds (33.3% form TSR).
* **Tier R0 (Never Succeeds):** Success on 0 of 3 seeds (0.0% form TSR).

---

## 5. Stop Conditions & Evaluation Criteria

* **PASS:** $V_4$ demonstrates a statistically significant form-level TSR advantage ($p < 0.05$, paired Wilcoxon) over $V_0$, $\ge 70\%$ of forms achieve R3/R2 reproducibility, and telemetry/restoration audits report zero violations.
* **CONDITIONAL PASS:** $V_4$ maintains a substantial positive effect ($\ge 60\%$ TSR), but variance across seeds is elevated or the effect is localized to specific form subclasses. Claim must be narrowed accordingly.
* **FAIL:** $V_4$ advantage collapses ($p \ge 0.05$ or TSR $< 40\%$), or protocol/telemetry invariants are breached. Stop and investigate.
