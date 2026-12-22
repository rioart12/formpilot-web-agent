"""
Builder script to generate the 24 Pilot Dynamic Web Forms and Ground Truth Specifications.
F1 (Static Baseline): 4 forms
F2 (Conditional Reveal): 4 forms
F3 (Hidden Coupling): 4 forms
F4 (Multi-hop Cascades): 4 forms
F5 (Dynamic Structural Mutation): 4 forms
F6 (Cross-Field Validation / Debounce): 4 forms
"""

import json
from pathlib import Path

FORMS_DIR = Path(__file__).parent / "environments" / "forms"
GROUND_TRUTH_DIR = Path(__file__).parent / "ground_truth"


def generate_all_pilot_forms():
    FORMS_DIR.mkdir(parents=True, exist_ok=True)
    GROUND_TRUTH_DIR.mkdir(parents=True, exist_ok=True)

    forms_meta = []

    # =========================================================================
    # F1: Independent Static Baseline (4 forms)
    # =========================================================================

    # F1_01: Static Job App (existing)
    forms_meta.append({
        "form_id": "F1_01",
        "category": "F1",
        "file_name": "f1_01_job_app.html",
        "title": "Job Application Form",
        "task_instruction": "Submit job application with full name, email, experience, and portfolio.",
        "user_profile": {
            "full_name": "Alice Smith",
            "email": "alice@example.com",
            "phone": "555-0199",
            "years_experience": "2-4",
            "portfolio_url": "https://github.com/alicesmith",
        },
        "dependencies": [],  # Zero dynamic dependencies
    })

    # F1_02: Contact & Feedback
    f1_02_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F1_02: Contact & Feedback</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:500px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select,textarea{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Customer Feedback Form</h2>
    <form id="feedback-form">
      <div class="form-group"><label for="customer_name">Customer Name *</label><input type="text" id="customer_name" name="customer_name" required></div>
      <div class="form-group"><label for="contact_email">Email Address *</label><input type="email" id="contact_email" name="contact_email" required></div>
      <div class="form-group"><label for="feedback_category">Category *</label><select id="feedback_category" name="feedback_category" required><option value="">-- Select --</option><option value="Support">Product Support</option><option value="Billing">Billing Issue</option><option value="Feature">Feature Request</option></select></div>
      <div class="form-group"><label for="urgency_level">Urgency Level</label><select id="urgency_level" name="urgency_level"><option value="Low">Low</option><option value="Medium">Medium</option><option value="High">High</option></select></div>
      <div class="form-group"><label for="comments">Comments *</label><input type="text" id="comments" name="comments" required></div>
      <button type="submit" id="submit_btn" class="btn">Send Feedback</button>
      <div id="submission_status" class="success-msg">Feedback submitted successfully!</div>
    </form>
  </div>
  <script>document.getElementById('feedback-form').addEventListener('submit',function(e){e.preventDefault();document.getElementById('submission_status').style.display='block';});</script>
</body>
</html>"""
    (FORMS_DIR / "f1_02_contact_feedback.html").write_text(f1_02_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F1_02",
        "category": "F1",
        "file_name": "f1_02_contact_feedback.html",
        "title": "Customer Feedback",
        "task_instruction": "Submit customer feedback with name, email, category, urgency, and comments.",
        "user_profile": {
            "customer_name": "Bob Jones",
            "contact_email": "bob@example.com",
            "feedback_category": "Support",
            "urgency_level": "Medium",
            "comments": "Great service but need billing update.",
        },
        "dependencies": [],
    })

    # F1_03: User Profile Settings
    f1_03_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F1_03: User Profile Settings</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:500px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>User Profile Settings</h2>
    <form id="profile-form">
      <div class="form-group"><label for="username">Username *</label><input type="text" id="username" name="username" required></div>
      <div class="form-group"><label for="display_name">Display Name *</label><input type="text" id="display_name" name="display_name" required></div>
      <div class="form-group"><label for="timezone">Preferred Timezone *</label><select id="timezone" name="timezone" required><option value="">-- Select Timezone --</option><option value="UTC">UTC</option><option value="EST">Eastern Time (EST)</option><option value="PST">Pacific Time (PST)</option></select></div>
      <div class="form-group"><label for="language">Interface Language</label><select id="language" name="language"><option value="en">English</option><option value="es">Spanish</option><option value="fr">French</option></select></div>
      <button type="submit" id="submit_btn" class="btn">Save Settings</button>
      <div id="submission_status" class="success-msg">Settings saved successfully!</div>
    </form>
  </div>
  <script>document.getElementById('profile-form').addEventListener('submit',function(e){e.preventDefault();document.getElementById('submission_status').style.display='block';});</script>
</body>
</html>"""
    (FORMS_DIR / "f1_03_profile_settings.html").write_text(f1_03_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F1_03",
        "category": "F1",
        "file_name": "f1_03_profile_settings.html",
        "title": "User Profile Settings",
        "task_instruction": "Configure user profile settings with username, display name, timezone, and language.",
        "user_profile": {
            "username": "charlie99",
            "display_name": "Charlie Brown",
            "timezone": "EST",
            "language": "en",
        },
        "dependencies": [],
    })

    # F1_04: Event RSVP
    f1_04_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F1_04: Event RSVP</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:500px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Tech Conference RSVP</h2>
    <form id="rsvp-form">
      <div class="form-group"><label for="attendee_name">Attendee Full Name *</label><input type="text" id="attendee_name" name="attendee_name" required></div>
      <div class="form-group"><label for="attendee_email">Work Email *</label><input type="email" id="attendee_email" name="attendee_email" required></div>
      <div class="form-group"><label for="dietary_preference">Dietary Preference</label><select id="dietary_preference" name="dietary_preference"><option value="None">None</option><option value="Vegetarian">Vegetarian</option><option value="Vegan">Vegan</option><option value="GlutenFree">Gluten Free</option></select></div>
      <div class="form-group"><label for="tshirt_size">T-Shirt Size *</label><select id="tshirt_size" name="tshirt_size" required><option value="">-- Size --</option><option value="S">Small</option><option value="M">Medium</option><option value="L">Large</option><option value="XL">X-Large</option></select></div>
      <button type="submit" id="submit_btn" class="btn">Register RSVP</button>
      <div id="submission_status" class="success-msg">RSVP registered successfully!</div>
    </form>
  </div>
  <script>document.getElementById('rsvp-form').addEventListener('submit',function(e){e.preventDefault();document.getElementById('submission_status').style.display='block';});</script>
</body>
</html>"""
    (FORMS_DIR / "f1_04_event_rsvp.html").write_text(f1_04_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F1_04",
        "category": "F1",
        "file_name": "f1_04_event_rsvp.html",
        "title": "Tech Conference RSVP",
        "task_instruction": "Register conference RSVP with name, email, dietary preference, and t-shirt size.",
        "user_profile": {
            "attendee_name": "Diana Prince",
            "attendee_email": "diana@themyscira.org",
            "dietary_preference": "Vegetarian",
            "tshirt_size": "M",
        },
        "dependencies": [],
    })

    # =========================================================================
    # F2: Simple Conditional Reveal (4 forms)
    # =========================================================================

    # F2_01: Scholarship Application (existing)
    forms_meta.append({
        "form_id": "F2_01",
        "category": "F2",
        "file_name": "f2_conditional_scholarship.html",
        "title": "Scholarship Application (Conditional Reveal)",
        "task_instruction": "Apply for scholarship as Student with full name, university name, and student ID.",
        "user_profile": {
            "applicant_type": "Student",
            "full_name": "Alice Smith",
            "university_name": "MIT",
            "student_id": "ST12345",
        },
        "dependencies": [
            {"source": "applicant_type", "condition_value": "Student", "effect": "REVEALS", "target": "university_name"},
            {"source": "applicant_type", "condition_value": "Student", "effect": "REVEALS", "target": "student_id"},
            {"source": "applicant_type", "condition_value": "Student", "effect": "REQUIRES", "target": "student_id"},
            {"source": "applicant_type", "condition_value": "Student", "effect": "REQUIRES", "target": "university_name"},
        ],
    })

    # F2_02: Vehicle Insurance Quote
    f2_02_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F2_02: Vehicle Insurance Quote</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:520px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.hidden-section{display:none;margin-top:12px;padding:16px;background:#f3f4f6;border-radius:6px;border-left:4px solid #3b82f6}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Vehicle Insurance Quote</h2>
    <form id="insurance-form">
      <div class="form-group"><label for="vehicle_type">Vehicle Type *</label><select id="vehicle_type" name="vehicle_type" required><option value="">-- Select --</option><option value="Car">Passenger Car</option><option value="Motorcycle">Motorcycle</option></select></div>
      <div class="form-group"><label for="driver_name">Primary Driver Name *</label><input type="text" id="driver_name" name="driver_name" required></div>
      <div id="motorcycle_section" class="hidden-section">
        <div class="form-group"><label for="helmet_brand">DOT Helmet Brand *</label><input type="text" id="helmet_brand" name="helmet_brand"></div>
        <div class="form-group"><label for="engine_cc">Engine Displacement (CC) *</label><input type="number" id="engine_cc" name="engine_cc"></div>
      </div>
      <div id="car_section" class="hidden-section">
        <div class="form-group"><label for="car_body_type">Car Body Style *</label><select id="car_body_type" name="car_body_type"><option value="Sedan">Sedan</option><option value="SUV">SUV</option></select></div>
      </div>
      <button type="submit" id="submit_btn" class="btn">Calculate Quote</button>
      <div id="submission_status" class="success-msg">Insurance quote calculated successfully!</div>
    </form>
  </div>
  <script>
    const vt = document.getElementById('vehicle_type');
    const ms = document.getElementById('motorcycle_section');
    const cs = document.getElementById('car_section');
    const hb = document.getElementById('helmet_brand');
    const cc = document.getElementById('engine_cc');
    vt.addEventListener('change', function() {
      if(this.value === 'Motorcycle') {
        ms.style.display = 'block'; cs.style.display = 'none';
        hb.required = true; cc.required = true;
      } else if(this.value === 'Car') {
        ms.style.display = 'none'; cs.style.display = 'block';
        hb.required = false; cc.required = false;
      } else {
        ms.style.display = 'none'; cs.style.display = 'none';
        hb.required = false; cc.required = false;
      }
    });
    document.getElementById('insurance-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f2_02_insurance_quote.html").write_text(f2_02_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F2_02",
        "category": "F2",
        "file_name": "f2_02_insurance_quote.html",
        "title": "Vehicle Insurance Quote",
        "task_instruction": "Calculate motorcycle insurance quote with driver name, helmet brand, and engine cc.",
        "user_profile": {
            "vehicle_type": "Motorcycle",
            "driver_name": "Evelyn Reed",
            "helmet_brand": "Shoei",
            "engine_cc": "650",
        },
        "dependencies": [
            {"source": "vehicle_type", "condition_value": "Motorcycle", "effect": "REVEALS", "target": "helmet_brand"},
            {"source": "vehicle_type", "condition_value": "Motorcycle", "effect": "REVEALS", "target": "engine_cc"},
            {"source": "vehicle_type", "condition_value": "Motorcycle", "effect": "REQUIRES", "target": "helmet_brand"},
            {"source": "vehicle_type", "condition_value": "Motorcycle", "effect": "REQUIRES", "target": "engine_cc"},
        ],
    })

    # F2_03: Medical Patient Intake
    f2_03_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F2_03: Medical Patient Intake</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:520px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.hidden-section{display:none;margin-top:12px;padding:16px;background:#f3f4f6;border-radius:6px;border-left:4px solid #3b82f6}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Patient Clinical Intake</h2>
    <form id="medical-form">
      <div class="form-group"><label for="patient_name">Patient Full Name *</label><input type="text" id="patient_name" name="patient_name" required></div>
      <div class="form-group"><label for="has_chronic_condition">Has Chronic Health Condition? *</label><select id="has_chronic_condition" name="has_chronic_condition" required><option value="">-- Select --</option><option value="No">No</option><option value="Yes">Yes</option></select></div>
      <div id="chronic_details_section" class="hidden-section">
        <div class="form-group"><label for="condition_details">Condition Diagnosis *</label><input type="text" id="condition_details" name="condition_details"></div>
        <div class="form-group"><label for="primary_physician">Managing Physician Name *</label><input type="text" id="primary_physician" name="primary_physician"></div>
      </div>
      <button type="submit" id="submit_btn" class="btn">Register Patient</button>
      <div id="submission_status" class="success-msg">Patient registered successfully!</div>
    </form>
  </div>
  <script>
    const hcc = document.getElementById('has_chronic_condition');
    const cds = document.getElementById('chronic_details_section');
    const cd = document.getElementById('condition_details');
    const pp = document.getElementById('primary_physician');
    hcc.addEventListener('change', function() {
      if(this.value === 'Yes') {
        cds.style.display = 'block'; cd.required = true; pp.required = true;
      } else {
        cds.style.display = 'none'; cd.required = false; pp.required = false;
      }
    });
    document.getElementById('medical-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f2_03_medical_triage.html").write_text(f2_03_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F2_03",
        "category": "F2",
        "file_name": "f2_03_medical_triage.html",
        "title": "Patient Clinical Intake",
        "task_instruction": "Register clinical intake for patient with chronic condition details and physician.",
        "user_profile": {
            "patient_name": "Franklin Wright",
            "has_chronic_condition": "Yes",
            "condition_details": "Asthma",
            "primary_physician": "Dr. Sarah Connor",
        },
        "dependencies": [
            {"source": "has_chronic_condition", "condition_value": "Yes", "effect": "REVEALS", "target": "condition_details"},
            {"source": "has_chronic_condition", "condition_value": "Yes", "effect": "REVEALS", "target": "primary_physician"},
            {"source": "has_chronic_condition", "condition_value": "Yes", "effect": "REQUIRES", "target": "condition_details"},
            {"source": "has_chronic_condition", "condition_value": "Yes", "effect": "REQUIRES", "target": "primary_physician"},
        ],
    })

    # F2_04: Club Membership Tier
    f2_04_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F2_04: Club Membership</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:520px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.hidden-section{display:none;margin-top:12px;padding:16px;background:#f3f4f6;border-radius:6px;border-left:4px solid #3b82f6}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Club Membership Enrollment</h2>
    <form id="club-form">
      <div class="form-group"><label for="member_name">Member Full Name *</label><input type="text" id="member_name" name="member_name" required></div>
      <div class="form-group"><label for="membership_tier">Membership Tier *</label><select id="membership_tier" name="membership_tier" required><option value="">-- Select Tier --</option><option value="Standard">Standard</option><option value="VIP">VIP Executive</option></select></div>
      <div id="vip_section" class="hidden-section">
        <div class="form-group"><label for="concierge_preference">Concierge Assigned Desk *</label><input type="text" id="concierge_preference" name="concierge_preference"></div>
        <div class="form-group"><label for="lounge_pass_id">Executive Lounge Card ID *</label><input type="text" id="lounge_pass_id" name="lounge_pass_id"></div>
      </div>
      <button type="submit" id="submit_btn" class="btn">Confirm Enrollment</button>
      <div id="submission_status" class="success-msg">Membership enrolled successfully!</div>
    </form>
  </div>
  <script>
    const mt = document.getElementById('membership_tier');
    const vs = document.getElementById('vip_section');
    const cp = document.getElementById('concierge_preference');
    const lp = document.getElementById('lounge_pass_id');
    mt.addEventListener('change', function() {
      if(this.value === 'VIP') {
        vs.style.display = 'block'; cp.required = true; lp.required = true;
      } else {
        vs.style.display = 'none'; cp.required = false; lp.required = false;
      }
    });
    document.getElementById('club-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f2_04_membership_tier.html").write_text(f2_04_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F2_04",
        "category": "F2",
        "file_name": "f2_04_membership_tier.html",
        "title": "Club Membership Enrollment",
        "task_instruction": "Enroll in club as VIP Executive with member name, concierge desk, and lounge pass.",
        "user_profile": {
            "member_name": "George Sterling",
            "membership_tier": "VIP",
            "concierge_preference": "West Wing Desk",
            "lounge_pass_id": "VIP-9941",
        },
        "dependencies": [
            {"source": "membership_tier", "condition_value": "VIP", "effect": "REVEALS", "target": "concierge_preference"},
            {"source": "membership_tier", "condition_value": "VIP", "effect": "REVEALS", "target": "lounge_pass_id"},
            {"source": "membership_tier", "condition_value": "VIP", "effect": "REQUIRES", "target": "concierge_preference"},
            {"source": "membership_tier", "condition_value": "VIP", "effect": "REQUIRES", "target": "lounge_pass_id"},
        ],
    })

    # =========================================================================
    # F3: Hidden Conditional Dependency / Non-Obvious Coupling (4 forms)
    # =========================================================================

    # F3_01: Expatriate Tax Filing
    f3_01_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F3_01: Tax Residency Declaration</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:520px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.hidden-section{display:none;margin-top:12px;padding:16px;background:#f3f4f6;border-radius:6px;border-left:4px solid #6366f1}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Tax Residency Declaration</h2>
    <form id="tax-form">
      <div class="form-group"><label for="filer_name">Taxpayer Legal Name *</label><input type="text" id="filer_name" name="filer_name" required></div>
      <div class="form-group"><label for="residency_status">Residency Classification *</label><select id="residency_status" name="residency_status" required><option value="">-- Select Status --</option><option value="Resident">Domestic Resident</option><option value="Expatriate">Expatriate / Non-Resident</option></select></div>
      <div id="expat_section" class="hidden-section">
        <div class="form-group"><label for="foreign_tin">Foreign Taxpayer ID (TIN) *</label><input type="text" id="foreign_tin" name="foreign_tin"></div>
        <div class="form-group"><label for="tax_treaty_country">Treaty Domicile Jurisdiction *</label><input type="text" id="tax_treaty_country" name="tax_treaty_country"></div>
      </div>
      <button type="submit" id="submit_btn" class="btn">Submit Tax Return</button>
      <div id="submission_status" class="success-msg">Tax declaration submitted successfully!</div>
    </form>
  </div>
  <script>
    const rs = document.getElementById('residency_status');
    const es = document.getElementById('expat_section');
    const ft = document.getElementById('foreign_tin');
    const tc = document.getElementById('tax_treaty_country');
    rs.addEventListener('change', function() {
      if(this.value === 'Expatriate') {
        es.style.display = 'block'; ft.required = true; tc.required = true;
      } else {
        es.style.display = 'none'; ft.required = false; tc.required = false;
      }
    });
    document.getElementById('tax-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f3_01_tax_residency.html").write_text(f3_01_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F3_01",
        "category": "F3",
        "file_name": "f3_01_tax_residency.html",
        "title": "Tax Residency Declaration",
        "task_instruction": "Submit expatriate tax return with filer name, foreign TIN, and treaty country.",
        "user_profile": {
            "filer_name": "Helena Vance",
            "residency_status": "Expatriate",
            "foreign_tin": "DE-9948271",
            "tax_treaty_country": "Germany",
        },
        "dependencies": [
            {"source": "residency_status", "condition_value": "Expatriate", "effect": "REVEALS", "target": "foreign_tin"},
            {"source": "residency_status", "condition_value": "Expatriate", "effect": "REVEALS", "target": "tax_treaty_country"},
            {"source": "residency_status", "condition_value": "Expatriate", "effect": "REQUIRES", "target": "foreign_tin"},
            {"source": "residency_status", "condition_value": "Expatriate", "effect": "REQUIRES", "target": "tax_treaty_country"},
        ],
    })

    # F3_02: Software Enterprise Provisioning
    f3_02_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F3_02: Enterprise License Setup</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:520px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.hidden-section{display:none;margin-top:12px;padding:16px;background:#f3f4f6;border-radius:6px;border-left:4px solid #6366f1}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Enterprise Cloud Provisioning</h2>
    <form id="license-form">
      <div class="form-group"><label for="org_name">Organization Name *</label><input type="text" id="org_name" name="org_name" required></div>
      <div class="form-group"><label for="license_type">License Architecture *</label><select id="license_type" name="license_type" required><option value="">-- Select Architecture --</option><option value="Standard">Standard Workstation</option><option value="Enterprise">Enterprise SSO Cluster</option></select></div>
      <div class="form-group"><label for="single_user_key">Legacy Workstation License Key</label><input type="text" id="single_user_key" name="single_user_key"></div>
      <div id="enterprise_section" class="hidden-section">
        <div class="form-group"><label for="sso_domain">Corporate Identity SSO Domain *</label><input type="text" id="sso_domain" name="sso_domain"></div>
        <div class="form-group"><label for="saml_cert_url">SAML 2.0 Metadata URL *</label><input type="text" id="saml_cert_url" name="saml_cert_url"></div>
      </div>
      <button type="submit" id="submit_btn" class="btn">Provision License</button>
      <div id="submission_status" class="success-msg">Cloud license provisioned successfully!</div>
    </form>
  </div>
  <script>
    const lt = document.getElementById('license_type');
    const es = document.getElementById('enterprise_section');
    const suk = document.getElementById('single_user_key');
    const sd = document.getElementById('sso_domain');
    const sc = document.getElementById('saml_cert_url');
    lt.addEventListener('change', function() {
      if(this.value === 'Enterprise') {
        es.style.display = 'block'; sd.required = true; sc.required = true;
        suk.disabled = true; suk.value = '';
      } else {
        es.style.display = 'none'; sd.required = false; sc.required = false;
        suk.disabled = false;
      }
    });
    document.getElementById('license-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f3_02_software_license.html").write_text(f3_02_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F3_02",
        "category": "F3",
        "file_name": "f3_02_software_license.html",
        "title": "Enterprise Cloud Provisioning",
        "task_instruction": "Provision Enterprise license with org name, SSO domain, and SAML metadata URL.",
        "user_profile": {
            "org_name": "Acme Corp",
            "license_type": "Enterprise",
            "sso_domain": "sso.acme.com",
            "saml_cert_url": "https://sso.acme.com/metadata.xml",
        },
        "dependencies": [
            {"source": "license_type", "condition_value": "Enterprise", "effect": "REVEALS", "target": "sso_domain"},
            {"source": "license_type", "condition_value": "Enterprise", "effect": "REVEALS", "target": "saml_cert_url"},
            {"source": "license_type", "condition_value": "Enterprise", "effect": "REQUIRES", "target": "sso_domain"},
            {"source": "license_type", "condition_value": "Enterprise", "effect": "DISABLES", "target": "single_user_key"},
        ],
    })

    # F3_03: Cargo Dangerous Goods Declaration
    f3_03_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F3_03: Hazardous Freight</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:520px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.hidden-section{display:none;margin-top:12px;padding:16px;background:#f3f4f6;border-radius:6px;border-left:4px solid #6366f1}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Cargo Dangerous Goods Dispatch</h2>
    <form id="freight-form">
      <div class="form-group"><label for="shipper_name">Consignor Full Name *</label><input type="text" id="shipper_name" name="shipper_name" required></div>
      <div class="form-group"><label for="contains_hazmat">Contains Hazardous / Lithium Goods? *</label><select id="contains_hazmat" name="contains_hazmat" required><option value="">-- Select --</option><option value="No">Standard Cargo</option><option value="Yes">Hazardous Materials</option></select></div>
      <div id="hazmat_box" class="hidden-section">
        <div class="form-group"><label for="un_dg_code">UN Dangerous Goods Spec Code *</label><input type="text" id="un_dg_code" name="un_dg_code"></div>
      </div>
      <div class="form-group"><label for="courier_method">Shipping Method *</label><select id="courier_method" name="courier_method" required><option value="AIR" id="opt_air">Priority Express Air</option><option value="FREIGHT" id="opt_freight">Specialized Ground Freight</option></select></div>
      <button type="submit" id="submit_btn" class="btn">Dispatch Freight</button>
      <div id="submission_status" class="success-msg">Freight consignment submitted successfully!</div>
    </form>
  </div>
  <script>
    const ch = document.getElementById('contains_hazmat');
    const hb = document.getElementById('hazmat_box');
    const ud = document.getElementById('un_dg_code');
    const oa = document.getElementById('opt_air');
    const cm = document.getElementById('courier_method');
    ch.addEventListener('change', function() {
      if(this.value === 'Yes') {
        hb.style.display = 'block'; ud.required = true;
        oa.disabled = true; cm.value = 'FREIGHT';
      } else {
        hb.style.display = 'none'; ud.required = false;
        oa.disabled = false;
      }
    });
    document.getElementById('freight-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f3_03_shipping_hazardous.html").write_text(f3_03_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F3_03",
        "category": "F3",
        "file_name": "f3_03_shipping_hazardous.html",
        "title": "Cargo Dangerous Goods Dispatch",
        "task_instruction": "Dispatch hazardous freight with consignor name, UN code, and specialized ground freight.",
        "user_profile": {
            "shipper_name": "Ian Malcolm",
            "contains_hazmat": "Yes",
            "un_dg_code": "UN-3481",
            "courier_method": "FREIGHT",
        },
        "dependencies": [
            {"source": "contains_hazmat", "condition_value": "Yes", "effect": "REVEALS", "target": "un_dg_code"},
            {"source": "contains_hazmat", "condition_value": "Yes", "effect": "REQUIRES", "target": "un_dg_code"},
            {"source": "contains_hazmat", "condition_value": "Yes", "effect": "DISABLES", "target": "opt_air"},
        ],
    })

    # F3_04: High-Value Banking KYC
    f3_04_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F3_04: Banking Compliance KYC</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:520px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.hidden-section{display:none;margin-top:12px;padding:16px;background:#f3f4f6;border-radius:6px;border-left:4px solid #6366f1}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Private Banking Account Setup</h2>
    <form id="bank-form">
      <div class="form-group"><label for="beneficiary_name">Beneficiary Full Name *</label><input type="text" id="beneficiary_name" name="beneficiary_name" required></div>
      <div class="form-group"><label for="account_structure">Account Structure *</label><select id="account_structure" name="account_structure" required><option value="">-- Select Structure --</option><option value="Individual">Individual Personal</option><option value="Trust">Fiduciary Offshore Trust</option></select></div>
      <div id="trust_section" class="hidden-section">
        <div class="form-group"><label for="trustee_name">Designated Trustee Name *</label><input type="text" id="trustee_name" name="trustee_name"></div>
        <div class="form-group"><label for="source_of_wealth">Primary Source of Wealth *</label><input type="text" id="source_of_wealth" name="source_of_wealth"></div>
      </div>
      <button type="submit" id="submit_btn" class="btn">Establish Account</button>
      <div id="submission_status" class="success-msg">Private banking account established successfully!</div>
    </form>
  </div>
  <script>
    const as = document.getElementById('account_structure');
    const ts = document.getElementById('trust_section');
    const tn = document.getElementById('trustee_name');
    const sw = document.getElementById('source_of_wealth');
    as.addEventListener('change', function() {
      if(this.value === 'Trust') {
        ts.style.display = 'block'; tn.required = true; sw.required = true;
      } else {
        ts.style.display = 'none'; tn.required = false; sw.required = false;
      }
    });
    document.getElementById('bank-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f3_04_banking_compliance.html").write_text(f3_04_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F3_04",
        "category": "F3",
        "file_name": "f3_04_banking_compliance.html",
        "title": "Private Banking Account Setup",
        "task_instruction": "Establish private trust account with beneficiary, trustee name, and wealth source.",
        "user_profile": {
            "beneficiary_name": "Julia Roberts",
            "account_structure": "Trust",
            "trustee_name": "Geneva Fiduciary SA",
            "source_of_wealth": "Real Estate Liquidation",
        },
        "dependencies": [
            {"source": "account_structure", "condition_value": "Trust", "effect": "REVEALS", "target": "trustee_name"},
            {"source": "account_structure", "condition_value": "Trust", "effect": "REVEALS", "target": "source_of_wealth"},
            {"source": "account_structure", "condition_value": "Trust", "effect": "REQUIRES", "target": "trustee_name"},
            {"source": "account_structure", "condition_value": "Trust", "effect": "REQUIRES", "target": "source_of_wealth"},
        ],
    })

    # =========================================================================
    # F4: Multi-hop Cascades (A -> B -> C -> D) (4 forms)
    # =========================================================================

    # F4_01: Customs Declaration (existing)
    forms_meta.append({
        "form_id": "F4_01",
        "category": "F4",
        "file_name": "f4_multihop_customs.html",
        "title": "Customs Export Declaration (Multi-Hop Cascade)",
        "task_instruction": "Register commercial non-EU declaration with broker ID and tariff category.",
        "user_profile": {
            "declaration_type": "Commercial",
            "export_region": "Non-EU",
            "customs_broker_id": "BROKER99",
            "tariff_category": "GENERAL",
            "shipping_mode": "STANDARD",
        },
        "dependencies": [
            {"source": "declaration_type", "condition_value": "Commercial", "effect": "REVEALS", "target": "export_region"},
            {"source": "export_region", "condition_value": "Non-EU", "effect": "REVEALS", "target": "customs_broker_id"},
            {"source": "export_region", "condition_value": "Non-EU", "effect": "REVEALS", "target": "tariff_category"},
        ],
    })

    # F4_02: Work Visa Cascade
    f4_02_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F4_02: Work Visa Cascade</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:540px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.hidden-block{display:none;margin-top:12px;padding:14px;background:#f8fafc;border-radius:6px;border-left:4px solid #6366f1}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Specialist Work Visa Application</h2>
    <form id="visa-form">
      <div class="form-group"><label for="applicant_name">Applicant Full Name *</label><input type="text" id="applicant_name" name="applicant_name" required></div>
      <div class="form-group"><label for="travel_purpose">Purpose of Travel *</label><select id="travel_purpose" name="travel_purpose" required><option value="">-- Select Purpose --</option><option value="Tourism">Tourism</option><option value="Employment">Specialist Employment</option></select></div>
      <div id="hop1_sponsor" class="hidden-block">
        <div class="form-group"><label for="sponsor_category">Sponsoring Entity *</label><select id="sponsor_category" name="sponsor_category"><option value="">-- Select --</option><option value="Individual">Individual</option><option value="Corporate">Registered Corporate</option></select></div>
      </div>
      <div id="hop2_corporate" class="hidden-block">
        <div class="form-group"><label for="tax_registration_id">Sponsor Corporate Tax ID *</label><input type="text" id="tax_registration_id" name="tax_registration_id"></div>
        <div class="form-group"><label for="work_permit_code">National Labor Permit Clearance *</label><input type="text" id="work_permit_code" name="work_permit_code"></div>
      </div>
      <button type="submit" id="submit_btn" class="btn">Submit Visa Request</button>
      <div id="submission_status" class="success-msg">Visa application submitted successfully!</div>
    </form>
  </div>
  <script>
    const tp = document.getElementById('travel_purpose');
    const h1 = document.getElementById('hop1_sponsor');
    const sc = document.getElementById('sponsor_category');
    const h2 = document.getElementById('hop2_corporate');
    const tr = document.getElementById('tax_registration_id');
    const wp = document.getElementById('work_permit_code');
    tp.addEventListener('change', function() {
      if(this.value === 'Employment') { h1.style.display = 'block'; sc.required = true; }
      else { h1.style.display = 'none'; sc.required = false; h2.style.display = 'none'; }
    });
    sc.addEventListener('change', function() {
      if(this.value === 'Corporate') { h2.style.display = 'block'; tr.required = true; wp.required = true; }
      else { h2.style.display = 'none'; tr.required = false; wp.required = false; }
    });
    document.getElementById('visa-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f4_02_visa_application.html").write_text(f4_02_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F4_02",
        "category": "F4",
        "file_name": "f4_02_visa_application.html",
        "title": "Specialist Work Visa Application",
        "task_instruction": "Apply for corporate employment visa with applicant name, corporate sponsor, tax ID, and labor permit.",
        "user_profile": {
            "applicant_name": "Kenji Sato",
            "travel_purpose": "Employment",
            "sponsor_category": "Corporate",
            "tax_registration_id": "CORP-88210",
            "work_permit_code": "PERMIT-7719",
        },
        "dependencies": [
            {"source": "travel_purpose", "condition_value": "Employment", "effect": "REVEALS", "target": "sponsor_category"},
            {"source": "sponsor_category", "condition_value": "Corporate", "effect": "REVEALS", "target": "tax_registration_id"},
            {"source": "sponsor_category", "condition_value": "Corporate", "effect": "REVEALS", "target": "work_permit_code"},
        ],
    })

    # F4_03: Hardware RMA Cascade
    f4_03_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F4_03: Hardware RMA</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:540px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.hidden-block{display:none;margin-top:12px;padding:14px;background:#f8fafc;border-radius:6px;border-left:4px solid #6366f1}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Hardware Return Merchandise Authorization (RMA)</h2>
    <form id="rma-form">
      <div class="form-group"><label for="device_sku">Device Hardware Model SKU *</label><input type="text" id="device_sku" name="device_sku" required></div>
      <div class="form-group"><label for="claim_reason">Claim Justification *</label><select id="claim_reason" name="claim_reason" required><option value="">-- Select --</option><option value="Unwanted">Unwanted Product</option><option value="Defective">Defective Hardware</option></select></div>
      <div id="hop1_defect" class="hidden-block">
        <div class="form-group"><label for="defect_classification">Defect Subsystem *</label><select id="defect_classification" name="defect_classification"><option value="">-- Select Subsystem --</option><option value="Display">Display Glitch</option><option value="Power">Internal Battery / Power Failure</option></select></div>
      </div>
      <div id="hop2_power" class="hidden-block">
        <div class="form-group"><label for="battery_batch_id">Battery Batch Manufacture ID *</label><input type="text" id="battery_batch_id" name="battery_batch_id"></div>
        <div class="form-group"><label for="rma_depot">Designated Return Logistics Depot *</label><input type="text" id="rma_depot" name="rma_depot"></div>
      </div>
      <button type="submit" id="submit_btn" class="btn">Issue RMA Ticket</button>
      <div id="submission_status" class="success-msg">RMA ticket authorized successfully!</div>
    </form>
  </div>
  <script>
    const cr = document.getElementById('claim_reason');
    const h1 = document.getElementById('hop1_defect');
    const dc = document.getElementById('defect_classification');
    const h2 = document.getElementById('hop2_power');
    const bb = document.getElementById('battery_batch_id');
    const rd = document.getElementById('rma_depot');
    cr.addEventListener('change', function() {
      if(this.value === 'Defective') { h1.style.display = 'block'; dc.required = true; }
      else { h1.style.display = 'none'; dc.required = false; h2.style.display = 'none'; }
    });
    dc.addEventListener('change', function() {
      if(this.value === 'Power') { h2.style.display = 'block'; bb.required = true; rd.required = true; }
      else { h2.style.display = 'none'; bb.required = false; rd.required = false; }
    });
    document.getElementById('rma-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f4_03_hardware_rma.html").write_text(f4_03_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F4_03",
        "category": "F4",
        "file_name": "f4_03_hardware_rma.html",
        "title": "Hardware RMA Cascade",
        "task_instruction": "Issue RMA for defective power hardware with battery batch ID and depot.",
        "user_profile": {
            "device_sku": "ROUTER-AX50",
            "claim_reason": "Defective",
            "defect_classification": "Power",
            "battery_batch_id": "BAT-2024-Q1",
            "rma_depot": "Depot-Frankfurt",
        },
        "dependencies": [
            {"source": "claim_reason", "condition_value": "Defective", "effect": "REVEALS", "target": "defect_classification"},
            {"source": "defect_classification", "condition_value": "Power", "effect": "REVEALS", "target": "battery_batch_id"},
            {"source": "defect_classification", "condition_value": "Power", "effect": "REVEALS", "target": "rma_depot"},
        ],
    })

    # F4_04: Commercial Mortgage Pipeline
    f4_04_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F4_04: Mortgage Pipeline</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:540px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.hidden-block{display:none;margin-top:12px;padding:14px;background:#f8fafc;border-radius:6px;border-left:4px solid #6366f1}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Commercial Property Underwriting Pipeline</h2>
    <form id="mortgage-form">
      <div class="form-group"><label for="borrower_entity">Borrowing Entity Legal Title *</label><input type="text" id="borrower_entity" name="borrower_entity" required></div>
      <div class="form-group"><label for="property_category">Underlying Property Category *</label><select id="property_category" name="property_category" required><option value="">-- Select --</option><option value="Residential">Residential Multi-Family</option><option value="Commercial">Commercial / Industrial</option></select></div>
      <div id="hop1_zoning" class="hidden-block">
        <div class="form-group"><label for="zoning_classification">Municipal Zoning Code *</label><select id="zoning_classification" name="zoning_classification"><option value="">-- Select Zoning --</option><option value="Retail">Retail Commercial</option><option value="Industrial">Heavy Industrial M-2</option></select></div>
      </div>
      <div id="hop2_environmental" class="hidden-block">
        <div class="form-group"><label for="environmental_audit_no">Phase I EPA Environmental Clearance *</label><input type="text" id="environmental_audit_no" name="environmental_audit_no"></div>
        <div class="form-group"><label for="auditor_license">Accredited Environmental Auditor ID *</label><input type="text" id="auditor_license" name="auditor_license"></div>
      </div>
      <button type="submit" id="submit_btn" class="btn">Register Commercial File</button>
      <div id="submission_status" class="success-msg">Commercial underwriting file submitted successfully!</div>
    </form>
  </div>
  <script>
    const pc = document.getElementById('property_category');
    const h1 = document.getElementById('hop1_zoning');
    const zc = document.getElementById('zoning_classification');
    const h2 = document.getElementById('hop2_environmental');
    const ea = document.getElementById('environmental_audit_no');
    const al = document.getElementById('auditor_license');
    pc.addEventListener('change', function() {
      if(this.value === 'Commercial') { h1.style.display = 'block'; zc.required = true; }
      else { h1.style.display = 'none'; zc.required = false; h2.style.display = 'none'; }
    });
    zc.addEventListener('change', function() {
      if(this.value === 'Industrial') { h2.style.display = 'block'; ea.required = true; al.required = true; }
      else { h2.style.display = 'none'; ea.required = false; al.required = false; }
    });
    document.getElementById('mortgage-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f4_04_mortgage_pipeline.html").write_text(f4_04_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F4_04",
        "category": "F4",
        "file_name": "f4_04_mortgage_pipeline.html",
        "title": "Commercial Property Underwriting Pipeline",
        "task_instruction": "Register commercial industrial mortgage with entity, zoning, EPA clearance, and auditor ID.",
        "user_profile": {
            "borrower_entity": "Apex Industrial Holdings LLC",
            "property_category": "Commercial",
            "zoning_classification": "Industrial",
            "environmental_audit_no": "EPA-PHASE1-9982",
            "auditor_license": "AUD-4412",
        },
        "dependencies": [
            {"source": "property_category", "condition_value": "Commercial", "effect": "REVEALS", "target": "zoning_classification"},
            {"source": "zoning_classification", "condition_value": "Industrial", "effect": "REVEALS", "target": "environmental_audit_no"},
            {"source": "zoning_classification", "condition_value": "Industrial", "effect": "REVEALS", "target": "auditor_license"},
        ],
    })

    # =========================================================================
    # F5: Dynamic Structural Mutation & Options Mutation (4 forms)
    # =========================================================================

    # F5_01: E-Commerce Multi-Rail Checkout
    f5_01_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F5_01: Multi-Rail Checkout</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:520px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.hidden-block{display:none;margin-top:12px;padding:14px;background:#f8fafc;border-radius:6px;border-left:4px solid #10b981}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Secure Payment Gateway</h2>
    <form id="checkout-form">
      <div class="form-group"><label for="billing_name">Payer Legal Name *</label><input type="text" id="billing_name" name="billing_name" required></div>
      <div class="form-group"><label for="payment_rail">Settlement Payment Rail *</label><select id="payment_rail" name="payment_rail" required><option value="">-- Select Payment Method --</option><option value="CARD">Credit / Debit Card</option><option value="CRYPTO">Decentralized Web3 Wallet</option></select></div>
      <div id="card_region" class="hidden-block">
        <div class="form-group"><label for="card_pan">Card Primary Account Number (PAN) *</label><input type="text" id="card_pan" name="card_pan"></div>
        <div class="form-group"><label for="card_cvv">Card Security Code (CVV) *</label><input type="text" id="card_cvv" name="card_cvv"></div>
      </div>
      <div id="crypto_region" class="hidden-block">
        <div class="form-group"><label for="wallet_address">Public Web3 Receiving Address *</label><input type="text" id="wallet_address" name="wallet_address"></div>
        <div class="form-group"><label for="chain_network">Settlement L1 / L2 Network *</label><select id="chain_network" name="chain_network"><option value="ETH">Ethereum Mainnet</option><option value="MATIC">Polygon PoS</option></select></div>
      </div>
      <button type="submit" id="submit_btn" class="btn">Authorize Settlement</button>
      <div id="submission_status" class="success-msg">Payment authorized successfully!</div>
    </form>
  </div>
  <script>
    const pr = document.getElementById('payment_rail');
    const cr = document.getElementById('card_region');
    const xr = document.getElementById('crypto_region');
    const cp = document.getElementById('card_pan');
    const cv = document.getElementById('card_cvv');
    const wa = document.getElementById('wallet_address');
    pr.addEventListener('change', function() {
      if(this.value === 'CARD') {
        cr.style.display = 'block'; cp.required = true; cv.required = true;
        xr.style.display = 'none'; wa.required = false;
      } else if(this.value === 'CRYPTO') {
        cr.style.display = 'none'; cp.required = false; cv.required = false;
        xr.style.display = 'block'; wa.required = true;
      } else {
        cr.style.display = 'none'; xr.style.display = 'none';
        cp.required = false; cv.required = false; wa.required = false;
      }
    });
    document.getElementById('checkout-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f5_01_ecommerce_checkout.html").write_text(f5_01_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F5_01",
        "category": "F5",
        "file_name": "f5_01_ecommerce_checkout.html",
        "title": "Secure Payment Gateway",
        "task_instruction": "Authorize crypto settlement with billing name, wallet address, and chain network.",
        "user_profile": {
            "billing_name": "Satoshi Nakamoto",
            "payment_rail": "CRYPTO",
            "wallet_address": "0x71C...3a9",
            "chain_network": "ETH",
        },
        "dependencies": [
            {"source": "payment_rail", "condition_value": "CRYPTO", "effect": "REVEALS", "target": "wallet_address"},
            {"source": "payment_rail", "condition_value": "CRYPTO", "effect": "REVEALS", "target": "chain_network"},
            {"source": "payment_rail", "condition_value": "CRYPTO", "effect": "HIDES", "target": "card_pan"},
        ],
    })

    # F5_02: Subscription Tier Options Mutation
    f5_02_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F5_02: Subscription Options Mutation</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:520px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>SaaS Subscription Tiering</h2>
    <form id="sub-form">
      <div class="form-group"><label for="account_email">Account Email *</label><input type="email" id="account_email" name="account_email" required></div>
      <div class="form-group"><label for="billing_period">Billing Cadence *</label><select id="billing_period" name="billing_period" required><option value="">-- Select Cadence --</option><option value="Monthly">Monthly Recurring</option><option value="Annual">Annual Upfront</option></select></div>
      <div class="form-group"><label for="plan_tier">Selected Plan Tier *</label><select id="plan_tier" name="plan_tier" required><option value="Standard">Standard Tier</option><option value="Professional">Professional Tier</option></select></div>
      <div class="form-group"><label for="promo_code">Applied Promotion Code</label><input type="text" id="promo_code" name="promo_code"></div>
      <button type="submit" id="submit_btn" class="btn">Confirm Subscription</button>
      <div id="submission_status" class="success-msg">Subscription activated successfully!</div>
    </form>
  </div>
  <script>
    const bp = document.getElementById('billing_period');
    const pt = document.getElementById('plan_tier');
    const pc = document.getElementById('promo_code');
    bp.addEventListener('change', function() {
      if(this.value === 'Annual') {
        pt.innerHTML = '<option value="Standard">Standard Tier</option><option value="Professional">Professional Tier</option><option value="FounderLifetime">Founder Lifetime Edition</option>';
        pc.value = 'ANNUAL20';
      } else {
        pt.innerHTML = '<option value="Standard">Standard Tier</option><option value="Professional">Professional Tier</option>';
        pc.value = '';
      }
    });
    document.getElementById('sub-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f5_02_subscription_plan.html").write_text(f5_02_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F5_02",
        "category": "F5",
        "file_name": "f5_02_subscription_plan.html",
        "title": "SaaS Subscription Tiering",
        "task_instruction": "Activate annual subscription with email, Founder Lifetime plan, and promo code.",
        "user_profile": {
            "account_email": "dev@startup.io",
            "billing_period": "Annual",
            "plan_tier": "FounderLifetime",
            "promo_code": "ANNUAL20",
        },
        "dependencies": [
            {"source": "billing_period", "condition_value": "Annual", "effect": "CHANGES_OPTIONS", "target": "plan_tier"},
            {"source": "billing_period", "condition_value": "Annual", "effect": "MUTATES_VALUE", "target": "promo_code"},
        ],
    })

    # F5_03: Rental Vehicle Logistics Fleet
    f5_03_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F5_03: Logistics Fleet Rental</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:520px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.hidden-block{display:none;margin-top:12px;padding:14px;background:#f8fafc;border-radius:6px;border-left:4px solid #10b981}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Commercial Vehicle Fleet Dispatch</h2>
    <form id="fleet-form">
      <div class="form-group"><label for="renter_name">Renter Entity Name *</label><input type="text" id="renter_name" name="renter_name" required></div>
      <div class="form-group"><label for="fleet_category">Vehicle Class *</label><select id="fleet_category" name="fleet_category" required><option value="">-- Select Class --</option><option value="Sedan">Sedan Fleet</option><option value="HeavyTruck">Commercial Heavy Truck</option></select></div>
      <div class="form-group"><label for="depot_location">Pickup Logistics Yard *</label><select id="depot_location" name="depot_location" required><option value="Downtown">Downtown Central Depot</option><option value="Airport">Airport Hub</option></select></div>
      <div id="truck_license_section" class="hidden-block">
        <div class="form-group"><label for="cdl_license_number">CDL Heavy Haul Endorsement *</label><input type="text" id="cdl_license_number" name="cdl_license_number"></div>
      </div>
      <button type="submit" id="submit_btn" class="btn">Reserve Fleet</button>
      <div id="submission_status" class="success-msg">Fleet reservation confirmed successfully!</div>
    </form>
  </div>
  <script>
    const fc = document.getElementById('fleet_category');
    const dl = document.getElementById('depot_location');
    const tls = document.getElementById('truck_license_section');
    const cdl = document.getElementById('cdl_license_number');
    fc.addEventListener('change', function() {
      if(this.value === 'HeavyTruck') {
        dl.innerHTML = '<option value="FreightHub">Intermodal Freight Hub</option><option value="Harbor">Deepwater Port Depot</option>';
        tls.style.display = 'block'; cdl.required = true;
      } else {
        dl.innerHTML = '<option value="Downtown">Downtown Central Depot</option><option value="Airport">Airport Hub</option>';
        tls.style.display = 'none'; cdl.required = false;
      }
    });
    document.getElementById('fleet-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f5_03_rental_fleet.html").write_text(f5_03_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F5_03",
        "category": "F5",
        "file_name": "f5_03_rental_fleet.html",
        "title": "Commercial Vehicle Fleet Dispatch",
        "task_instruction": "Reserve heavy truck fleet at Intermodal Freight Hub with CDL endorsement.",
        "user_profile": {
            "renter_name": "Bering Logistics",
            "fleet_category": "HeavyTruck",
            "depot_location": "FreightHub",
            "cdl_license_number": "CDL-CLASS-A-7729",
        },
        "dependencies": [
            {"source": "fleet_category", "condition_value": "HeavyTruck", "effect": "CHANGES_OPTIONS", "target": "depot_location"},
            {"source": "fleet_category", "condition_value": "HeavyTruck", "effect": "REVEALS", "target": "cdl_license_number"},
            {"source": "fleet_category", "condition_value": "HeavyTruck", "effect": "REQUIRES", "target": "cdl_license_number"},
        ],
    })

    # F5_04: Technical Summit Pass Registration
    f5_04_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F5_04: Technical Summit Registration</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:520px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.hidden-block{display:none;margin-top:12px;padding:14px;background:#f8fafc;border-radius:6px;border-left:4px solid #10b981}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Developer Summit Pass Assignment</h2>
    <form id="summit-form">
      <div class="form-group"><label for="delegate_name">Delegate Full Name *</label><input type="text" id="delegate_name" name="delegate_name" required></div>
      <div class="form-group"><label for="ticket_tier">Access Tier *</label><select id="ticket_tier" name="ticket_tier" required><option value="">-- Select Access --</option><option value="General">Keynote General Admission</option><option value="Workshop">Hands-on Technical Workshop</option></select></div>
      <div class="form-group"><label for="track_session">Track Session Selection *</label><select id="track_session" name="track_session" required><option value="MainStage">Mainstage Opening</option></select></div>
      <div id="prereq_section" class="hidden-block">
        <div class="form-group"><label for="github_handle">GitHub Profile Handle *</label><input type="text" id="github_handle" name="github_handle"></div>
      </div>
      <button type="submit" id="submit_btn" class="btn">Register Delegate</button>
      <div id="submission_status" class="success-msg">Delegate registered successfully!</div>
    </form>
  </div>
  <script>
    const tt = document.getElementById('ticket_tier');
    const ts = document.getElementById('track_session');
    const ps = document.getElementById('prereq_section');
    const gh = document.getElementById('github_handle');
    tt.addEventListener('change', function() {
      if(this.value === 'Workshop') {
        ts.innerHTML = '<option value="LabDistributed">Lab: Distributed Systems Architecture</option><option value="LabSecurity">Lab: Zero Trust Kernel</option>';
        ps.style.display = 'block'; gh.required = true;
      } else {
        ts.innerHTML = '<option value="MainStage">Mainstage Opening</option>';
        ps.style.display = 'none'; gh.required = false;
      }
    });
    document.getElementById('summit-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f5_04_event_ticketing.html").write_text(f5_04_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F5_04",
        "category": "F5",
        "file_name": "f5_04_event_ticketing.html",
        "title": "Developer Summit Pass Assignment",
        "task_instruction": "Register technical workshop delegate with name, distributed systems lab, and GitHub handle.",
        "user_profile": {
            "delegate_name": "Linus Sterling",
            "ticket_tier": "Workshop",
            "track_session": "LabDistributed",
            "github_handle": "lsterling",
        },
        "dependencies": [
            {"source": "ticket_tier", "condition_value": "Workshop", "effect": "CHANGES_OPTIONS", "target": "track_session"},
            {"source": "ticket_tier", "condition_value": "Workshop", "effect": "REVEALS", "target": "github_handle"},
            {"source": "ticket_tier", "condition_value": "Workshop", "effect": "REQUIRES", "target": "github_handle"},
        ],
    })

    # =========================================================================
    # F6: Cross-Field Validation & Asynchronous Debounce (4 forms)
    # =========================================================================

    # F6_01: Micro-Loan Underwriting (existing)
    forms_meta.append({
        "form_id": "F6_01",
        "category": "F6",
        "file_name": "f6_cross_validation_loan.html",
        "title": "Commercial Micro-Loan Application",
        "task_instruction": "Submit loan application with income 1000, loan 10000, term 24, and guarantor.",
        "user_profile": {
            "monthly_income": "1000",
            "loan_amount": "10000",
            "loan_term_months": "24",
            "guarantor_name": "Robert Smith",
        },
        "dependencies": [
            {"source": "loan_amount", "condition_value": "10000", "effect": "REQUIRES", "target": "guarantor_name"},
            {"source": "loan_amount", "condition_value": "10000", "effect": "CHANGES_VALIDATION", "target": "guarantor_name"},
        ],
    })

    # F6_02: Cross-Account Wire Limit Check
    f6_02_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F6_02: Corporate Fund Transfer</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:540px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.alert-banner{display:none;margin-bottom:16px;padding:12px;background:#fef2f2;border:1px solid #fecaca;color:#991b1b;border-radius:6px;font-size:13px;font-weight:500}.spinner{display:none;font-size:12px;color:#6b7280;margin-top:4px}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Interbank Wire Authorization</h2>
    <div id="transfer_risk_alert" class="alert-banner" role="alert">⚠️ Transfer exceeds daily limit threshold ($5,000). A designated 2FA Authorization Token is required.</div>
    <form id="transfer-form">
      <div class="form-group"><label for="account_holder">Account Holder Title *</label><input type="text" id="account_holder" name="account_holder" required></div>
      <div class="form-group"><label for="transfer_amount">Wire Amount ($) *</label><input type="number" id="transfer_amount" name="transfer_amount" min="100" required><div id="wire_spinner" class="spinner">Verifying risk ledger...</div></div>
      <div class="form-group"><label for="auth_token">Dual-Control 2FA Token</label><input type="text" id="auth_token" name="auth_token"></div>
      <button type="submit" id="submit_btn" class="btn">Execute Wire</button>
      <div id="submission_status" class="success-msg">Wire transferred successfully!</div>
    </form>
  </div>
  <script>
    const ta = document.getElementById('transfer_amount');
    const al = document.getElementById('transfer_risk_alert');
    const at = document.getElementById('auth_token');
    const sp = document.getElementById('wire_spinner');
    let timer = null;
    ta.addEventListener('input', function() {
      sp.style.display = 'block';
      clearTimeout(timer);
      timer = setTimeout(() => {
        sp.style.display = 'none';
        const val = parseFloat(ta.value) || 0;
        if(val > 5000) {
          al.style.display = 'block'; at.required = true;
        } else {
          al.style.display = 'none'; at.required = false;
        }
      }, 250);
    });
    document.getElementById('transfer-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f6_02_fund_transfer.html").write_text(f6_02_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F6_02",
        "category": "F6",
        "file_name": "f6_02_fund_transfer.html",
        "title": "Interbank Wire Authorization",
        "task_instruction": "Authorize $8,000 wire transfer with account holder and dual-control token.",
        "user_profile": {
            "account_holder": "Apex Treasury Inc",
            "transfer_amount": "8000",
            "auth_token": "TOKEN-99482",
        },
        "dependencies": [
            {"source": "transfer_amount", "condition_value": "8000", "effect": "REQUIRES", "target": "auth_token"},
            {"source": "transfer_amount", "condition_value": "8000", "effect": "CHANGES_VALIDATION", "target": "auth_token"},
        ],
    })

    # F6_03: Line of Credit Multiplier
    f6_03_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F6_03: Line of Credit Extension</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:540px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.alert-banner{display:none;margin-bottom:16px;padding:12px;background:#fef2f2;border:1px solid #fecaca;color:#991b1b;border-radius:6px;font-size:13px;font-weight:500}.spinner{display:none;font-size:12px;color:#6b7280;margin-top:4px}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Revolving Credit Limit Request</h2>
    <div id="credit_alert" class="alert-banner" role="alert">⚠️ Requested credit multiplier exceeds standard uncollateralized tier. Verification document required.</div>
    <form id="credit-form">
      <div class="form-group"><label for="applicant_ssn_last4">SSN Last 4 Digits *</label><input type="text" id="applicant_ssn_last4" name="applicant_ssn_last4" required></div>
      <div class="form-group"><label for="annual_income">Annual Declared Income ($) *</label><input type="number" id="annual_income" name="annual_income" min="10000" required></div>
      <div class="form-group"><label for="requested_limit">Requested Credit Limit ($) *</label><input type="number" id="requested_limit" name="requested_limit" min="1000" required><div id="credit_spinner" class="spinner">Validating bureau ratios...</div></div>
      <div class="form-group"><label for="proof_of_income_doc">Certified Tax Transcript Doc ID</label><input type="text" id="proof_of_income_doc" name="proof_of_income_doc"></div>
      <button type="submit" id="submit_btn" class="btn">Submit Request</button>
      <div id="submission_status" class="success-msg">Credit limit request registered successfully!</div>
    </form>
  </div>
  <script>
    const ai = document.getElementById('annual_income');
    const rl = document.getElementById('requested_limit');
    const al = document.getElementById('credit_alert');
    const pi = document.getElementById('proof_of_income_doc');
    const sp = document.getElementById('credit_spinner');
    let timer = null;
    function checkRatios() {
      sp.style.display = 'block';
      clearTimeout(timer);
      timer = setTimeout(() => {
        sp.style.display = 'none';
        const inc = parseFloat(ai.value) || 0;
        const lim = parseFloat(rl.value) || 0;
        if(inc > 0 && lim > 0.5 * inc) {
          al.style.display = 'block'; pi.required = true;
        } else {
          al.style.display = 'none'; pi.required = false;
        }
      }, 250);
    }
    ai.addEventListener('input', checkRatios);
    rl.addEventListener('input', checkRatios);
    document.getElementById('credit-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f6_03_credit_limit.html").write_text(f6_03_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F6_03",
        "category": "F6",
        "file_name": "f6_03_credit_limit.html",
        "title": "Revolving Credit Limit Request",
        "task_instruction": "Request $40,000 credit limit with SSN, income $50,000, and tax doc ID.",
        "user_profile": {
            "applicant_ssn_last4": "4491",
            "annual_income": "50000",
            "requested_limit": "40000",
            "proof_of_income_doc": "IRS-1040-TRANSCRIPT",
        },
        "dependencies": [
            {"source": "requested_limit", "condition_value": "40000", "effect": "REQUIRES", "target": "proof_of_income_doc"},
            {"source": "requested_limit", "condition_value": "40000", "effect": "CHANGES_VALIDATION", "target": "proof_of_income_doc"},
        ],
    })

    # F6_04: Cryptographic Key Pair Alignment
    f6_04_html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8"><title>F6_04: Key Alignment Policy</title>
  <style>body{font-family:sans-serif;margin:30px;background:#f9fafb}.card{max-width:540px;background:#fff;padding:24px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,0.1)}.form-group{margin-bottom:16px}label{display:block;font-weight:600;margin-bottom:6px;font-size:14px}input,select{width:100%;padding:8px 12px;border:1px solid #d1d5db;border-radius:6px;box-sizing:border-box;font-size:14px}.alert-banner{display:none;margin-bottom:16px;padding:12px;background:#fef2f2;border:1px solid #fecaca;color:#991b1b;border-radius:6px;font-size:13px;font-weight:500}.spinner{display:none;font-size:12px;color:#6b7280;margin-top:4px}.btn{background:#2563eb;color:#fff;border:none;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600}.success-msg{display:none;margin-top:16px;padding:12px;background:#ecfdf5;color:#065f46;border-radius:6px}</style>
</head>
<body>
  <div class="card">
    <h2>Hardware HSM Master Password Provisioning</h2>
    <div id="policy_alert" class="alert-banner" role="alert">⚠️ Key passphrases match requirement not satisfied or complexity below threshold. Signature required.</div>
    <form id="hsm-form">
      <div class="form-group"><label for="key_alias">HSM Key Identifier Label *</label><input type="text" id="key_alias" name="key_alias" required></div>
      <div class="form-group"><label for="master_passphrase">Master Key Passphrase *</label><input type="password" id="master_passphrase" name="master_passphrase" required></div>
      <div class="form-group"><label for="confirm_passphrase">Re-enter Passphrase *</label><input type="password" id="confirm_passphrase" name="confirm_passphrase" required><div id="hsm_spinner" class="spinner">Verifying entropy...</div></div>
      <div class="form-group"><label for="officer_pin">Security Officer Override PIN</label><input type="text" id="officer_pin" name="officer_pin"></div>
      <button type="submit" id="submit_btn" class="btn">Provision HSM Key</button>
      <div id="submission_status" class="success-msg">HSM Key provisioned successfully!</div>
    </form>
  </div>
  <script>
    const mp = document.getElementById('master_passphrase');
    const cp = document.getElementById('confirm_passphrase');
    const al = document.getElementById('policy_alert');
    const op = document.getElementById('officer_pin');
    const sp = document.getElementById('hsm_spinner');
    let timer = null;
    function verifyKeys() {
      sp.style.display = 'block';
      clearTimeout(timer);
      timer = setTimeout(() => {
        sp.style.display = 'none';
        if(mp.value && cp.value && mp.value !== cp.value) {
          al.style.display = 'block'; op.required = true;
        } else {
          al.style.display = 'none'; op.required = false;
        }
      }, 250);
    }
    mp.addEventListener('input', verifyKeys);
    cp.addEventListener('input', verifyKeys);
    document.getElementById('hsm-form').addEventListener('submit', function(e) {
      e.preventDefault(); document.getElementById('submission_status').style.display = 'block';
    });
  </script>
</body>
</html>"""
    (FORMS_DIR / "f6_04_password_policy.html").write_text(f6_04_html, encoding="utf-8")
    forms_meta.append({
        "form_id": "F6_04",
        "category": "F6",
        "file_name": "f6_04_password_policy.html",
        "title": "Hardware HSM Master Password Provisioning",
        "task_instruction": "Provision HSM key with key alias, master passphrase, and matching confirmation passphrase.",
        "user_profile": {
            "key_alias": "HSM-ROOT-CA-01",
            "master_passphrase": "CorrectEntropyPassword#99",
            "confirm_passphrase": "CorrectEntropyPassword#99",
            "officer_pin": "9921",
        },
        "dependencies": [
            {"source": "confirm_passphrase", "condition_value": "Mismatch", "effect": "REQUIRES", "target": "officer_pin"},
            {"source": "confirm_passphrase", "condition_value": "Mismatch", "effect": "CHANGES_VALIDATION", "target": "officer_pin"},
        ],
    })

    # Save Ground Truth for Evaluator ONLY
    for meta in forms_meta:
        gt_path = GROUND_TRUTH_DIR / f"{meta['form_id']}.json"
        with open(gt_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2)

    print(f"Successfully generated {len(forms_meta)} forms and ground-truth specs.")
    return forms_meta


if __name__ == "__main__":
    generate_all_pilot_forms()
