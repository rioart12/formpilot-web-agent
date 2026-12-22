# ACTIVE STATE-EFFECT DISCOVERY FOR RELIABLE LLM AGENTS IN DYNAMIC WEB FORMS
## Canonical Research Specification & System Design (Sections 1 – 42)

---

### 1. Research Position
* **Research Problem:** In dynamic multi-step web forms, interaction consequences cannot be fully determined from initial observations. Actions reveal/hide fields, alter requirements, mutate option sets, change validation constraints, alter field values, and branch workflows. The agent must learn: **what effect an action has on the current form state before relying on that effect for subsequent execution.**
* **Research Objective:** Investigate whether an LLM web agent can improve reliability by performing controlled, low-risk interactions to discover latent action-conditioned state effects during execution.
* **Proposed Method (ASD-Agent):** Active State-Effect Discovery Agent executing the cycle:
  $$\text{Observe} \to \text{Hypothesize} \to \text{Select Safe Probe} \to \text{Execute} \to \text{Measure State Delta} \to \text{Infer Effect} \to \text{Update Model} \to \text{Replan}$$

---

### 2. Critical Scope Definition
ASD-Agent is **NOT** claimed to be: the first web agent to explore websites, the first form dependency graph, the first world model for web agents, the first active-learning agent, or the first system to test web forms.
* *Prior Art Context:* FormNexus (arXiv:2402.00950) constructs Form Entity Relation Graphs via static DOM heuristics and submission error feedback for test generation; SCALE introduces active exploration for self-improving web agents; discriminative world models (arXiv:2609.02885) model action-conditioned resulting web states.
* *Defensible Research Niche:* **Online, risk-aware discovery of field-level action-conditioned state effects during live execution of dynamic web forms, followed by immediate use of the discovered effects for task replanning.**

---

### 3. Formal Environment Model
The environment is modeled as a partially observable stochastic transition system:
$$\mathcal{E} = \langle \mathcal{S}, \mathcal{A}, P, \mathcal{O}, \mathcal{R} \rangle$$
* $\mathcal{S}$: Latent complete form states.
* $\mathcal{A}$: Browser actions.
* $P(S_{t+1} \mid S_t, a_t, \xi_t)$: Transition distribution conditioned on runtime/environmental noise $\xi_t$ (asynchronous rendering, debounced events, network jitter).
* $\mathcal{O}$: Observation function mapping $S_t \to O_t$.
* $\mathcal{R}$: Task utility/reward.

---

### 4. State Representation
$$S_t = \langle V_t, R_t, E_t, C_t, X_t, Q_t, D_t \rangle$$
* $V_t$: Field visibility.
* $R_t$: Requiredness flags (`aria-required`, HTML5 `required`, schema rules).
* $E_t$: Enabled/interactable status (`disabled`, `aria-disabled`).
* $C_t$: Current values / entered text.
* $X_t$: Selectable option sets (dropdowns, radio buttons).
* $Q_t$: Active validation error messages and states.
* $D_t$: Structural DOM / Accessibility Tree representation.

**Three Strictly Separated Layers:**
1. *Latent State:* Actual state maintained by web application/server runtime.
2. *Observable State:* What is extracted through browser instrumentation ($O_t$).
3. *Learned Model:* What ASD-Agent believes about action-conditioned effects ($\hat{\mathcal{G}}_t$).

---

### 5. Observation Model
$$O_t = \mathcal{O}(S_t)$$
Captures DOM tree, accessibility tree, visible fields, interactive attributes, options, active validation banners, URL/route, and progress indicators. Initial observations contain clues, but do not expose unmounted or latent JavaScript branches.

---

### 6. Action Model & Risk Partitioning
Actions $a_t = \langle \text{op}, \text{target}, \text{val} \rangle$ where $\text{op} \in \{\texttt{fill}, \texttt{select}, \texttt{click}, \texttt{toggle}, \texttt{clear}, \texttt{next}, \texttt{back}, \texttt{submit}\}$.
$$\mathcal{A} = \mathcal{A}_{\text{safe}} \cup \mathcal{A}_{\text{commit}}$$
* $\mathcal{A}_{\text{safe}}$: Reversible in-field actions (radio selection, dropdown choice, checkbox toggle, temporary text input).
* $\mathcal{A}_{\text{commit}}$: High-risk/irreversible actions (`submit`, `pay`, `delete`, final confirmation). Must **never** be executed solely for exploration.

---

### 7. State-Effect Definition & Delta Filtering
$$\Delta O_t = O_{t+1} \ominus O_t$$
The deterministic state delta engine filters raw browser changes:
* **Ignored:** CSS animation classes, timestamps, dynamic session IDs, tracking pixels, ads, styling shifts.
* **Retained:** Field appearance/disappearance, enabled/disabled transitions, requiredness toggles, option domain changes, validation message appearances, route mutations.
* **Core Distinction:** Observed state change ($\Delta O$) vs. Inferred causal effect ($e$).

---

### 8. Causal Attribution Protocol (5-Level Hierarchy)
To avoid confusing correlation with causality:
* **Level 1 — Immediate Deterministic Delta:** State changes immediately following an action under controlled conditions.
* **Level 2 — Stability Verification:** Same action produces consistent $\Delta O$ across repeated matched trials.
* **Level 3 — Contrastive Verification:** Comparing $T(S, a)$ with alternative action $T(S, a')$.
* **Level 4 — Restoration Verification:** Reversing the action returns state variables within distance $d(S_{\text{restored}}, S_t) \le \epsilon$.
* **Level 5 — Counterfactual / Shadow Validation:** Executing candidate branches in an isolated browser fork.

---

### 9. Effect Taxonomy (10 Primitives)
Each learned effect is represented as:
$$e = \langle \text{source}, \text{condition}, \text{action}, \text{effect}, \text{target}, \text{context}, \text{evidence}, \text{confidence} \rangle$$
1. `REVEALS`: Source action renders target field visible.
2. `HIDES`: Source action removes target field from visibility/DOM.
3. `ENABLES`: Source action transitions target field from disabled to interactive.
4. `DISABLES`: Source action disables target field.
5. `REQUIRES`: Source action renders target field mandatory.
6. `UNREQUIRES`: Source action renders target field optional.
7. `CHANGES_OPTIONS`: Source action alters selectable domain of target dropdown/radio.
8. `CHANGES_VALIDATION`: Source action mutates target field's validation constraints.
9. `MUTATES_VALUE`: Source action programmatically computes or clears target field value.
10. `BRANCHES_WORKFLOW`: Source action changes target step of navigation controls.

---

### 10. Hypothesis Space
Candidate relationship:
$$h = \langle f_i, v, e_k, f_j \rangle$$
Context-dependent belief representation:
$$P(e_k \mid f_i, v, S_t)$$
Explicitly handles context-dependent transitions where an action has different consequences depending on other active selections.

---

### 11. Active Probe Selection Heuristic
$$a^* = \arg\max_{a \in \mathcal{A}_{\text{safe}}} \left[ \widehat{\text{IG}}(a) - \lambda_c \text{Cost}(a) - \lambda_r \text{Risk}(a) - \lambda_b \text{BudgetPenalty}(a) \right]$$
*Explicitly documented as an empirical acquisition heuristic, not an information-theoretically optimal policy.*

---

### 12. Information Gain Approximation
$$\widehat{\text{IG}}(a) = \mathcal{H}(H_t) - \mathbb{E}[\mathcal{H}(H_{t+1}) \mid a]$$
Approximated online via semantic relevance to missing task-required target fields and form topological uncertainty.

---

### 13. Risk Model Decomposition
$$\text{Risk}(a) = r_{\text{irreversibility}}(a) + r_{\text{externality}}(a) + r_{\text{state\_damage}}(a) + r_{\text{recovery\_difficulty}}(a)$$
Normalized across action types (e.g., radio selection: low; `Next`: moderate; `Submit`: high; `Payment`: critical).

---

### 14. Restoration Verification & Hysteresis Handling
A probe is reversible only if:
$$\text{Restore}(S_{t+1}, S_t) \implies d(S_{\text{restored}}, S_t) \le \epsilon$$
Where $d$ measures semantic state difference. Detects sticky/hysteresis UI behavior where unchecking an option does not hide revealed inputs.

---

### 15. Learned Behavioral Model $\hat{\mathcal{G}}_t$
$$\hat{\mathcal{G}}_t = (V, E_t)$$
A continuously updated directed behavioral graph where vertices $V$ represent fields/controls and edges $E_t$ represent verified effects with full provenance, context, evidence level, and confidence score.

---

### 16. Immediate Model-Driven Replanning
Upon edge promotion $\hat{\mathcal{G}}_t \to \hat{\mathcal{G}}_{t+1}$, the execution policy performs topological sorting over prerequisite revealer and enabler actions before assigning target profile values, preventing invalid submission blocks.

---

### 17. ASD-Agent Full Lifecycle
1. Initial Observation $\to$
2. State Extraction $\to$
3. Identify Task-Relevant Uncertainty $\to$
4. Generate Safe Candidate Probes $\to$
5. Estimate $\widehat{\text{IG}}$ and Risk $\to$
6. Select Optimal Probe $\to$
7. Execute Probe $\to$
8. Wait for State Stabilization $\to$
9. Extract Semantic State Delta $\to$
10. Infer Candidate Effect $\to$
11. Update Evidence / Confidence $\to$
12. Verify Restoration (if exploratory) $\to$
13. Update Learned Behavioral Graph $\hat{\mathcal{G}} \to$
14. Replan Execution Sequence $\to$
15. Continue Task Execution $\to$
16. Verify Submission Success.

---

### 18. Stabilization Protocol
Before computing $\Delta O_t$, the browser must satisfy:
$$\text{Stable}(O_t) \iff d(O_t, O_{t-\delta}) = 0 \quad \text{for } K \text{ consecutive checks}$$
Eliminates race conditions from debounced events, React re-renders, and network validation latency.

---

### 19. DynamicFormBench v2 Architecture
* **Stage A (Controlled Synthetic Suite):** Exact programmatic ground truth across categories:
  - `F1`: Independent static baseline.
  - `F2`: Simple conditional reveal (1-hop).
  - `F3`: Hidden conditional dependency (non-obvious coupling).
  - `F4`: Multi-hop cascades ($A \to B \to C \to D$).
  - `F5`: Dynamic structural mutation (multi-region replacement).
  - `F6`: Cross-field validation interaction ($A$ constrains validity of $B$).

---

### 20. Benchmark Sizing & Pilot Protocol
* **Pilot Suite:** 24 forms (4 per category F1–F6) to calibrate difficulty, detect bugs, measure execution variance, and verify failure mechanisms.
* **Final Sizing:** 120–240 forms determined empirically based on statistical power analysis of pilot variance.

---

### 21. Real-World Holdout Suite (DynamicFormBench-Wild)
Curated collection of live public forms (university registration, public service, job applications). Manually annotated by human experts with frozen offline snapshots and documented ground-truth protocols.

---

### 22. Ground Truth Specification Schema
JSON schema encoding form ID, seed, initial visible elements, allowed/prohibited actions, task profile, and ground-truth dependencies:
```json
{
  "form_id": "DFB_F4_017",
  "seed": 381742,
  "dependencies": [
    {
      "source": "applicant_type",
      "condition": { "operator": "EQUALS", "value": "Student" },
      "effect": "REVEALS",
      "target": "university",
      "context": { "education_level": "Postgraduate" },
      "is_reversible": true
    }
  ]
}
```

---

### 23. Benchmark Leakage Prevention
* **Domain Split:** Train (Jobs, Commerce) vs. Test (Insurance, Public Service).
* **Template Split:** Distinct structural layouts across splits.
* **Identifier Randomization:** Hash-randomized DOM IDs and CSS classes in test sets.
* **Logic Split:** Unseen multi-hop dependency topologies in evaluation set.

---

### 24. Baseline Suite
* **B1:** Reactive LLM Agent (ReAct).
* **B2:** DOM/A11y Agent with full interaction history.
* **B3:** General Exploration Agent (probes without explicit state-effect DAG).
* **B4:** Static Dependency Agent (pre-loaded with offline static graph).
* **B5:** Oracle Model (complete ground truth ceiling).
* **Ours:** ASD-Agent.

---

### 25. Fair Experimental Controls
Identical models, form instances, task goals, action budgets ($B_{\text{max}} = 40$), probe budgets ($B_{\text{probe}} = 12$), browsers, and random seeds.

---

### 26. Primary Metrics
* Dependency Precision ($P_{\text{dep}}$), Recall ($R_{\text{dep}}$), F1 ($F1_{\text{dep}}$).
* Task Success Rate ($\text{TSR}$).
* Invalid Action Rate ($\text{IAR}$).
* Probe Cost ($\text{PC}$).
* Backtracking Count ($\text{BC}$).
* Completion Cost / Steps.

---

### 27. Pre-Failure Discovery Rate (PFDR)
$$\text{PFDR} = \frac{\text{Potential Dependency Failures Detected Before Execution}}{\text{Total Potential Dependency Failures Encountered}}$$
Validated via counterfactual shadow browser execution to prevent circularity.

---

### 28. Ablation Suite (A0 – A7)
* `A0`: No active discovery (greedy only).
* `A1`: Random safe probing.
* `A2`: Uncertainty-only probing (max entropy).
* `A3`: Information-gain probing without risk penalty.
* `A4`: Information-gain + risk-aware probing.
* `A5`: No deterministic state-delta engine (raw LLM diffing).
* `A6`: No learned behavioral graph (raw text context).
* `A7`: No immediate replanning (passive discovery).

---

### 29. Research Questions (RQ1 – RQ4)
* **RQ1:** Can ASD-Agent discover latent field-level state effects during dynamic form execution?
* **RQ2:** Does active state-effect discovery improve end-to-end form completion?
* **RQ3:** Does risk-aware probe selection improve exploration efficiency and safety?
* **RQ4:** Does the learned behavioral model generalize to unseen form templates and dependency topologies?

---

### 30. Core Hypotheses (H1 – H4)
* **H1:** ASD-Agent achieves superior dependency F1 over reactive and generic exploration baselines.
* **H2:** ASD-Agent reduces invalid actions and backtracking on dependency-heavy forms.
* **H3:** Risk-aware information-guided probing reduces unnecessary probes compared to random exploration.
* **H4:** Immediate model-driven replanning improves task success over discovery without replanning.

---

### 31. Statistical Analysis Framework
* **Binary Outcomes (TSR):** McNemar’s test on paired instances.
* **Continuous Metrics:** Wilcoxon signed-rank test.
* **Uncertainty:** 95% Bootstrap Confidence Intervals ($B = 10,000$).
* **Multiple Comparisons:** Holm-Bonferroni correction ($p < 0.01$).

---

### 32. Failure Taxonomy (E1 – E10)
`E1`: Missed Effect, `E2`: False Effect, `E3`: Context Error, `E4`: Async Observation Error, `E5`: Semantic Effect Error, `E6`: Restoration Failure, `E7`: Validation Interpretation Error, `E8`: Replanning Error, `E9`: Exploration Overhead, `E10`: Premature Commit.

---

### 33. Scientific Integrity Constraints
* Probing score defined as an empirical acquisition heuristic.
* No claims of "first ever" or unverified global novelty.
* Zero fabricated metrics, citations, or benchmark scores.

---

### 34. System Architecture
Modular layered pipeline: FormPilot UI $\to$ Agent Controller $\to$ Observation Layer $\to$ State Extractor $\to$ Safe Probe Selector $\to$ Playwright $\to$ Stabilization Engine $\to$ State-Delta Engine $\to$ Effect Learner $\to$ Learned Behavioral DAG $\to$ Topological Replanner.

---

### 35. Technology Stack
* Python 3.11+, Playwright, FastAPI, React, Headless Chromium.
* Foundation models evaluated: Claude 3.5 Sonnet, GPT-4o, Amazon Bedrock Nova Pro.
* Infrastructure: Docker containers, S3 for trace storage, DynamoDB for model persistence.

---

### 36. Repository Architecture
```text
formpilot-research/
├── dynamic_form_bench/
│   ├── generator/
│   ├── templates/
│   ├── environments/
│   ├── ground_truth/
│   └── evaluator/
├── asd_agent/
│   ├── observation/
│   ├── state/
│   ├── probing/
│   ├── risk/
│   ├── effects/
│   ├── confidence/
│   ├── graph/
│   ├── replanning/
│   └── execution/
├── baselines/
├── experiments/
│   ├── pilot/
│   ├── benchmark/
│   └── statistics/
├── formpilot/
└── tests/
```

---

### 37. Development Sequence (Stage 1 – 13)
* **Stage 1:** Build four foundational manually designed dynamic web forms.
* **Stage 2:** Build deterministic state extractor.
* **Stage 3:** Build deterministic state-delta engine with stabilization.
* **Stage 4:** Build rule-based effect inference engine.
* **Stage 5:** Add LLM semantic hypothesis generator.
* **Stage 6:** Build basic reactive baseline (B1).
* **Stage 7:** Build random exploration baseline (B3).
* **Stage 8:** Build ASD risk-aware probe selector.
* **Stage 9:** Build learned behavioral graph ($\hat{\mathcal{G}}$).
* **Stage 10:** Integrate topological replanning.
* **Stage 11:** Run 24-form pilot evaluation.
* **Stage 12:** Scale DynamicFormBench based on pilot variance.
* **Stage 13:** Build FormPilot UI and Amazon Bedrock integration.

---

### 38. First Pilot Specification
24 forms (4 per category F1–F6) evaluated across B1, B2, B3, and ASD-Agent to identify timing problems, observation race conditions, and graph calibration errors before scaling.

---

### 39. Critical Scientific Efficiency Test
$$\text{Net Benefit} = \text{Reliability Gain} - \text{Exploration Cost}$$
Validates that active discovery yields meaningful reliability improvements that outweigh interaction and latency overheads.

---

### 40. Core Research Statement
> **Dynamic web forms expose action-conditioned state behavior that may not be fully recoverable from an initial observation. ASD-Agent investigates whether an LLM web agent can discover these latent effects through risk-aware active interaction and immediately incorporate the resulting behavioral model into subsequent task execution.**

---

### 41. Product Concept (FormPilot)
Assistive web co-pilot providing transparent runtime progress:
- Visualizing detected fields and candidate conditional behaviors.
- Indicating active safe probes and verified causal effects.
- Displaying the updated execution DAG and seeking user approval for commit actions.

---

### 42. Current Scientific Status
* **Grounding Confirmed:** Dynamic forms pose genuine reliability hurdles; world-model navigation, form testing (FormNexus), and web exploration exist as adjacent foundations.
* **Research Phase:** ASD-Agent is an empirical hypothesis and rigorous experimental framework awaiting formal empirical evaluation.
