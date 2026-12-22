# AUDIT REPORT: FROZEN CONFIGURATION & PROTOCOL INTEGRITY

**Date:** 2026-09-21  
**Auditor:** Adversarial Experimental Reviewer  
**Protocol Version:** 11.7.0_frozen  
**Manifest:** `experiments/validation_11_7/FROZEN_MANIFEST.json`

---

## 1. Pre-Execution Checklist Verification

| Item | Requirement | Verification Method | Status |
| :---: | :--- | :--- | :---: |
| **1** | 10 benchmark HTML forms exist | Checked `dynamic_form_bench/environments/forms/repaired/` (`d1_01` to `d10_01`) | **PASS** |
| **2** | 10 ground-truth files exist | Checked `dynamic_form_bench/ground_truth_repaired/` (`D1_01.json` to `D10_01.json`) | **PASS** |
| **3** | Manifest inclusion | All 10 HTML, 10 GT, and 14 agent source files hashed in manifest | **PASS** |
| **4** | Cryptographic hash stability | SHA-256 computed and persisted in `FROZEN_MANIFEST.json` | **PASS** |
| **5** | 5 variants independently instantiated | `create_agent` in runner instantiates separate agent instances per trial | **PASS** |
| **6** | Zero aliasing across variants | Distinct classes/modes: V0 (`ASDAgent(max_probes=0)`), V1 (`RandomExplorationAgent`), V2 (`ASDAgent(max_probes=0)`), V3 (`ASDAgent(AblationMode.S3)`), V4 (`ASDAgent(AblationMode.S5)`) | **PASS** |
| **7** | Clean environment reset | New Playwright browser context (`browser.new_context()`) opened and closed per trial | **PASS** |
| **8** | Zero browser state leakage | Cache, cookies, DOM mutations, and storage wiped per context closure | **PASS** |
| **9** | Zero behavioral graph leakage | `BehavioralGraph` is newly instantiated per trial inside agent instance | **PASS** |
| **10**| Probe counters reset correctly | `self.probe_count = 0` initialized in `BaseAgent.__init__` on every trial | **PASS** |
| **11**| Deterministic seed control | Seeds explicitly parameterized as `[41, 42, 43]` for Python `random.Random` | **PASS** |
| **12**| Standardized success detection | Uniform `BaseAgent.is_task_complete` inherited by all agents; verified against error banners | **PASS** |

---

## 2. Frozen Configuration Freeze Invariant

All files listed in `FROZEN_MANIFEST.json` are strictly frozen. No code, form, ground truth, prompt, or threshold will be modified during the execution or evaluation of Phase 11.7. Known failure modes on $D_3$ and $D_9$ will remain untouched as part of the evaluation matrix.
