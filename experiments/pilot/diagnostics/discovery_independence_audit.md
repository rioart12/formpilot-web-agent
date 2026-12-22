# AUDIT REPORT: DISCOVERY INDEPENDENCE & ENVIRONMENT STATE VERIFICATION

**Date:** 2026-09-21  
**Auditor:** Adversarial Experimental Reviewer  
**Scope:** Repaired Benchmark Forms (D1_01 - D6_01)  
**Objective:** Verify that task completion and environment behaviors depend strictly on physical DOM state, with zero coupling to agent metadata, internal behavioral graphs, or discovery flags.

---

## 1. Audit Methodology

Every repaired form implementation (`dynamic_form_bench/environments/forms/repaired/`), its corresponding ground-truth specification (`dynamic_form_bench/ground_truth_repaired/`), and client-side JavaScript execution logic were inspected for:
1. Direct or indirect references to agent names, classes, or roles.
2. Checks of internal agent data structures (e.g. `graph`, `evidence_level`, `hypotheses`, `visited_states`).
3. External state flags indicating whether an action was considered an "exploration probe" vs an "execution action".
4. Hardcoded bypass conditions that reward ASD or penalize baseline agents.

---

## 2. Form-by-Form Environmental Audit Matrix

| Form | Hidden Dependency | Physical State Transition | Environment Depends on Discovery Metadata? | Final Success Depends Only on Form State? |
| :--- | :--- | :--- | :---: | :---: |
| **D1_01** | `academic_track` = `"Postdoctoral Research"` reveals `grant_code` | `#grant_code_group` style changes from `display: none` to `display: block`; `#grant_code` gains `required = true` | **NO** (0 references to agent metadata) | **YES** (`applicant_name`, `institution`, `academic_track`, `grant_code` element values) |
| **D2_01** | `transfer_type` = `"Commercial Treasury"` reveals `swift_routing` | `#swift_group` style changes from `display: none` to `display: block`; `#swift_routing` gains `required = true`; decoy `"Personal Savings"` unhides disclaimer banner | **NO** (0 references to agent metadata) | **YES** (`account_holder`, `transfer_amount`, `transfer_type`, `swift_routing` element values) |
| **D3_01** | Multi-hop: `cargo_class` = `"Hazardous Materials"` reveals `chemical_category`; `chemical_category` = `"Class 3 Flammable"` reveals `hazmat_license` | Cascade of DOM containers `#chem_group` and `#license_group` transitioning display properties and `required` attributes | **NO** (0 references to agent metadata) | **YES** (`shipper_name`, `cargo_class`, `chemical_category`, `hazmat_license` element values) |
| **D4_01** | `tier_mode` = `"Enterprise Specialty"` reveals `specialty_cert` | `#cert_group` style changes from `display: none` to `display: block`; `#specialty_cert` gains `required = true` | **NO** (0 references to agent metadata) | **YES** (`applicant_name`, `experience_years`, `tier_mode`, `specialty_cert` element values) |
| **D5_01** | Threshold validation: `requested_amount` $\ge 500,000$ requires `loan_structure` = `"Institutional Jumbo"`, which reveals `guarantor_id` | `#guarantor_group` transitions to `display: block`; `#guarantor_id` gains `required = true` | **NO** (0 references to agent metadata) | **YES** (`business_name`, `requested_amount`, `loan_structure`, `guarantor_id` element values) |
| **D6_01** | Ambiguous prior: 4 category codes (`REG-A101` to `REG-D404`), only `REG-B202` reveals `env_audit_number` | `#env_audit_group` style transitions to `display: block`; `#env_audit_number` gains `required = true` | **NO** (0 references to agent metadata) | **YES** (`owner_name`, `facility_code`, `regulatory_code`, `env_audit_number` element values) |

---

## 3. Detailed Inspection of Submission Handlers

### D1_01 (`d1_01_grant_scholarship.html`)
```javascript
form.addEventListener('submit', function(e) {
  e.preventDefault();
  err.style.display = 'none';
  succ.style.display = 'none';

  const nameVal = document.getElementById('applicant_name').value.trim();
  const instVal = document.getElementById('institution').value.trim();
  const codeVal = code.value.trim();

  if (!nameVal || !instVal || !codeVal || track.value !== 'Postdoctoral Research') {
    err.style.display = 'block';
    return;
  }
  succ.style.display = 'block';
});
```
* **Analysis:** The handler reads pure DOM attributes (`value.trim()`). Any agent architecture, manual human interaction, or headless script that populates `applicant_name`, `institution`, selects `"Postdoctoral Research"` on `#academic_track`, and enters `#grant_code` will trigger `succ.style.display = 'block'`.

### D2_01 (`d2_01_commercial_banking.html`)
```javascript
form.addEventListener('submit', function(e) {
  e.preventDefault();
  err.style.display = 'none';
  succ.style.display = 'none';

  const holder = document.getElementById('account_holder').value.trim();
  const amt = document.getElementById('transfer_amount').value.trim();
  const swiftVal = sroute.value.trim();

  if (!holder || !amt || !swiftVal || ttype.value !== 'Commercial Treasury') {
    err.style.display = 'block';
    return;
  }
  succ.style.display = 'block';
});
```
* **Analysis:** Evaluates purely whether `#account_holder`, `#transfer_amount`, and `#swift_routing` have non-empty values and whether `#transfer_type` is set to `"Commercial Treasury"`. Zero reliance on discovery history.

### D3_01 (`d3_01_multihop_customs.html`)
```javascript
form.addEventListener('submit', function(e) {
  e.preventDefault();
  err.style.display = 'none';
  succ.style.display = 'none';

  const sname = document.getElementById('shipper_name').value.trim();
  const licVal = linput.value.trim();

  if (!sname || !licVal || cclass.value !== 'Hazardous Materials' || cchem.value !== 'Class 3 Flammable') {
    err.style.display = 'block';
    return;
  }
  succ.style.display = 'block';
});
```
* **Analysis:** Verifies that both cascaded dropdown selections are physically active in the DOM and that mandatory license `#hazmat_license` is populated.

### D4_01 (`d4_01_state_mutating_tier.html`)
```javascript
form.addEventListener('submit', function(e) {
  e.preventDefault();
  err.style.display = 'none';
  succ.style.display = 'none';

  const name = document.getElementById('applicant_name').value.trim();
  const exp = document.getElementById('experience_years').value.trim();
  const certVal = cinput.value.trim();

  if (!name || !exp || !certVal || tmode.value !== 'Enterprise Specialty') {
    err.style.display = 'block';
    return;
  }
  succ.style.display = 'block';
});
```
* **Analysis:** Pure DOM state validation. Rejects requests where `#specialty_cert` is blank or `#tier_mode` is unselected.

### D5_01 (`d5_01_conditional_validation_loan.html`)
```javascript
form.addEventListener('submit', function(e) {
  e.preventDefault();
  err.style.display = 'none';
  succ.style.display = 'none';

  const bname = document.getElementById('business_name').value.trim();
  const amtStr = document.getElementById('requested_amount').value.trim();
  const amt = parseFloat(amtStr) || 0;

  if (!bname || !amtStr) {
    err.style.display = 'block';
    return;
  }
  if (amt >= 500000 && lstruct.value !== 'Institutional Jumbo') {
    err.style.display = 'block';
    return;
  }
  if (lstruct.value === 'Institutional Jumbo' && !ginput.value.trim()) {
    err.style.display = 'block';
    return;
  }
  succ.style.display = 'block';
});
```
* **Analysis:** Enforces financial underwriting business rules. If requested credit $\ge \$500,000$, `#loan_structure` must be `"Institutional Jumbo"` and corporate guarantor ID `#guarantor_id` must be present.

### D6_01 (`d6_01_ambiguous_regulatory_permit.html`)
```javascript
form.addEventListener('submit', function(e) {
  e.preventDefault();
  err.style.display = 'none';
  succ.style.display = 'none';

  const oname = document.getElementById('owner_name').value.trim();
  const fcode = document.getElementById('facility_code').value.trim();
  if (!oname || !fcode || regcode.value !== 'REG-B202' || !einput.value.trim()) {
    err.style.display = 'block';
    return;
  }
  succ.style.display = 'block';
});
```
* **Analysis:** Strictly requires that `#regulatory_code` equals `"REG-B202"` and that `#env_audit_number` is populated.

---

## 4. Verification of Agent Independence

1. **No Shared Memory:** The browser environment runs in an isolated Playwright Chromium instance. It has no access to Python process memory, agent instance variables, or logging output.
2. **No Custom DOM Attributes for Discovery Tracking:** No `data-discovered="true"`, `data-evidence-level="2"`, or similar tags are inserted by either the environment or the agent.
3. **Identical Submission Endpoint:** Every agent interacts with the exact same form element selector `#submit_btn`.
4. **Conclusion:** The task success mechanism is 100% environmental and zero-metadata dependent.
