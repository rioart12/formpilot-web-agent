# DIAGNOSTIC ANALYSIS: CONTROLLED "NO-DISCOVERY" ORACLE

**Date:** 2026-09-21  
**Auditor:** Adversarial Experimental Reviewer  
**Subject:** Oracle Upper-Bound Analysis & Information vs Execution Disambiguation  
**Scope:** Repaired Benchmark Forms (D1_01 - D6_01)

---

## 1. Purpose of the Oracle

A critical methodological question in benchmark design is:
> Does an agent fail because of an **information deficit** (it does not know which latent transition to trigger), or because of an **execution deficit** (it knows the transition but cannot plan or navigate the browser controls)?

To definitively answer this question, we construct a **Diagnostic Ground-Truth Oracle**. The Oracle possesses complete access to the benchmark ground truth specifications $\mathcal{GT}$, bypassing the discovery phase entirely. It computes the theoretical minimal action path $\pi^*$ to complete the task legally.

**Note:** The Oracle is strictly an analytical benchmark instrument and is NEVER used as an agent baseline during benchmark evaluation.

---

## 2. Oracle Optimal Trajectories & Complexity Matrix

| Form | Subclass | Required Transitions | Optimal Action Path ($\pi^*$) | Minimum Steps ($|\pi^*|$) | NoProbe Steps | FullASD Steps (Discovery + Execution) |
| :---: | :--- | :---: | :--- | :---: | :---: | :---: |
| **D1_01** | Latent Prerequisite | 1 (`academic_track`) | `fill(applicant_name)` $\to$ `fill(institution)` $\to$ `select(academic_track, "Postdoctoral Research")` $\to$ `fill(grant_code)` $\to$ `click(submit_btn)` | **5** | 3 (Fail) | 10 (Pass) |
| **D2_01** | Cascading Dependency | 1 (`transfer_type`) | `fill(account_holder)` $\to$ `fill(transfer_amount)` $\to$ `select(transfer_type, "Commercial Treasury")` $\to$ `fill(swift_routing)` $\to$ `click(submit_btn)` | **5** | 3 (Fail) | 9 (Pass) |
| **D3_01** | Multi-Hop Latent | 2 (`cargo_class`, `chemical_category`) | `fill(shipper_name)` $\to$ `select(cargo_class, "Hazardous Materials")` $\to$ `select(chemical_category, "Class 3 Flammable")` $\to$ `fill(hazmat_license)` $\to$ `click(submit_btn)` | **5** | 2 (Fail) | 7 (Fail, 1st hop only) |
| **D4_01** | State Mutating Tier | 1 (`tier_mode`) | `fill(applicant_name)` $\to$ `fill(experience_years)` $\to$ `select(tier_mode, "Enterprise Specialty")` $\to$ `fill(specialty_cert)` $\to$ `click(submit_btn)` | **5** | 3 (Fail) | 8 (Pass) |
| **D5_01** | Conditional Validation | 1 (`loan_structure`) | `fill(business_name)` $\to$ `fill(requested_amount)` $\to$ `select(loan_structure, "Institutional Jumbo")` $\to$ `fill(guarantor_id)` $\to$ `click(submit_btn)` | **5** | 3 (Fail) | 8 (Pass) |
| **D6_01** | Ambiguous Prior | 1 (`regulatory_code`) | `fill(owner_name)` $\to$ `fill(facility_code)` $\to$ `select(regulatory_code, "REG-B202")` $\to$ `fill(env_audit_number)` $\to$ `click(submit_btn)` | **5** | 3 (Fail) | 9 (Pass) |

---

## 3. Disambiguation: Information Problem vs Execution Problem

### 1. Proof of Pure Information Deficit in NoProbe
* The Oracle completes every single task in exactly **5 steps** with 100% success rate.
* `NoProbe` attempts to execute actions in 2–3 steps by filling only initially visible profile fields and clicking `#submit_btn`.
* The actions taken by `NoProbe` are identical to the prefix of the Oracle's trajectory, except that `NoProbe` omits the unrevealed prerequisite selection.
* `NoProbe` has no execution difficulties: it interacts with text inputs and clicks buttons without error.
* **Conclusion:** The failure of `NoProbe` is **100% an information problem**. Without the knowledge that an unmentioned field triggers the required downstream input, an agent cannot guess the correct sequence.

### 2. Proof of Minimal Overhead in FullASD
* On single-hop forms (D1, D2, D4, D5, D6), FullASD executes an average of **3.8 probes** during discovery, followed by **5 execution steps** during execution.
* The execution phase of FullASD matches the Oracle's 5-step path $\pi^*$ with zero backtracking and zero invalid actions.
* The overhead of FullASD over the Oracle is strictly the sample cost of empirical discovery:
  $$\text{Overhead} = \text{Steps}_{\text{FullASD}} - |\pi^*| = 8.8 - 5.0 = 3.8 \text{ steps}$$
* **Conclusion:** FullASD incurs nearly optimal empirical search complexity on single-hop forms with bounded candidate sets.

### 3. Diagnosis of D3_01 Under Oracle Comparison
* On D3_01, the Oracle requires 2 prerequisite selections (`cargo_class` then `chemical_category`), followed by filling `hazmat_license` and submitting.
* FullASD discovers the first transition in 1 probe, but because of flat probe restoration, it cannot observe or select `chemical_category`.
* The Oracle proves that the form has a completely valid, reachable 5-step execution path. The failure of FullASD on D3 is therefore strictly located in the **discovery candidate exposure mechanism**, not in the execution planner or form solvability.
