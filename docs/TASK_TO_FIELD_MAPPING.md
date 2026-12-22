# Deterministic Task-to-Field Mapping

## Overview

A critical requirement of FormPilot is that the Large Language Model (Amazon Bedrock) does not directly manipulate browser controls. Instead, the LLM produces structured intent, and a deterministic validation layer binds intent values to verified DOM controls.

---

## Mapping Pipeline

1. **Entity Extraction**:
   Task text is parsed into key-value pairs (e.g. `applicant_name: "Dr. Robert Chen"`).

2. **Candidate Field Identification**:
   For each extracted value, candidate fields in the target form schema are scored based on:
   - Exact ID or name equality (score = 1.0)
   - Domain synonym group membership (score = 0.95)
   - Label token similarity (score = 0.60 to 0.90)
   - Select option text or value matching (score = 0.85)

3. **Type Compatibility & Option Coercion**:
   - For `<select>` elements, the system validates that the target value exists among `<option>` tags, coercing natural text (e.g. "Stanford University") to option value ("Stanford").
   - For numeric inputs, formatting characters (such as currency symbols or commas) are stripped.

4. **Ambiguity Handling**:
   If two candidate fields score within 0.05 of each other (e.g. two separate department fields with identical labels), FormPilot flags an ambiguity and pauses for user clarification rather than guessing.

5. **Hidden Requirement Detection**:
   If an extracted entity belongs to a known field family but is not currently visible or enabled in the DOM, FormPilot marks it as a hidden required field, triggering ASD discovery.

---

## Synonym Taxonomy

FormPilot maintains domain synonym clusters to map natural task phrases to common web field naming conventions:
- **Identity**: `applicant_name`, `full_name`, `name`, `officer_name`, `investigator`, `principal_investigator`
- **Organization**: `institution`, `university`, `organization`, `company`, `affiliation`
- **Grant / Reference**: `grant_code`, `lab_grant_code`, `grant_number`, `lab_code`, `award_code`
- **Accounts**: `account_type`, `account_structure`, `category`
- **Banking**: `routing_code`, `routing_number`, `domestic_routing_identifier`, `aba_number`
- **Mandates**: `wire_mandate`, `authorization_mandate`, `mandate_code`
- **Logistics**: `usdot_number`, `usdot`, `dot_number`, `carrier_type`
- **Environment**: `environmental_permit`, `hazmat_code`, `facility_type`
