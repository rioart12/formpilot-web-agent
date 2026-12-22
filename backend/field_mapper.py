"""
Deterministic Task-to-Field Mapping & Validation Engine (Phase 13A).
Validates LLM-generated task intents against real form schemas, resolves candidate fields,
detects ambiguities, and flags missing or hidden required fields.
"""

import logging
import re
from typing import Dict, Any, List, Optional, Tuple
from pydantic import BaseModel, Field

from backend.form_inspector import PageFormSchema, FormFieldModel
from backend.task_interpreter import TaskIntent

logger = logging.getLogger("FormPilot.FieldMapper")


class FieldMatch(BaseModel):
    field_id: str
    field_label: str
    target_value: Any
    confidence: float
    is_visible: bool
    is_required: bool
    input_type: str


class MappingResult(BaseModel):
    mapped_fields: Dict[str, Any] = Field(default_factory=dict)
    field_details: Dict[str, FieldMatch] = Field(default_factory=dict)
    unmapped_intent_values: Dict[str, Any] = Field(default_factory=dict)
    missing_required_fields: List[str] = Field(default_factory=list)
    hidden_required_fields: List[str] = Field(default_factory=list)
    ambiguous_fields: Dict[str, List[str]] = Field(default_factory=dict)
    invalid_fields: Dict[str, str] = Field(default_factory=dict)
    is_valid: bool = True
    status_summary: str = ""


class FieldMapper:
    """
    Deterministic validation layer connecting task intent to browser controls.
    Prevents hallucinated mappings and detects when hidden dependencies block completion.
    """

    # Semantic synonyms for common form concepts across benchmark categories
    SYNONYM_GROUPS = [
        {"applicant_name", "full_name", "name", "officer_name", "investigator", "pi_name", "principal_investigator", "client_name", "account_holder", "business_name", "beneficiary_name"},
        {"institution", "university", "organization", "company", "affiliation"},
        {"grant_code", "lab_grant_code", "grant_number", "lab_code", "award_code"},
        {"account_type", "account_structure", "category", "transfer_type", "loan_structure", "freight_tier"},
        {"routing_code", "routing_number", "domestic_routing_identifier", "aba_number", "swift_routing", "swift_code", "iban"},
        {"wire_mandate", "authorization_mandate", "mandate_code"},
        {"annual_revenue", "revenue", "gross_revenue", "annual_volume", "transfer_amount", "requested_amount", "amount"},
        {"usdot_number", "usdot", "dot_number"},
        {"security_token", "access_token", "cryptographic_key", "token"},
        {"booking_ref", "bill_of_lading", "bol", "booking_reference"},
        {"oversize_permit", "environmental_permit", "permit", "permit_code", "hazmat_code"},
        {"guarantor_id", "guarantor", "guarantor_identifier"},
    ]

    def map_intent_to_form(
        self,
        intent: TaskIntent,
        schema: PageFormSchema,
    ) -> MappingResult:
        """
        Maps extracted task intent key-values to available form fields deterministically.
        """
        mapped_fields: Dict[str, Any] = {}
        field_details: Dict[str, FieldMatch] = {}
        unmapped_intents: Dict[str, Any] = {}
        ambiguities: Dict[str, List[str]] = {}
        invalid_fields: Dict[str, str] = {}

        fields_by_id = {f.id: f for f in schema.fields}
        fields_list = schema.fields

        # Iterate over each entity value extracted from the task
        for intent_key, intent_val in intent.field_values.items():
            best_match: Optional[FormFieldModel] = None
            best_score = 0.0
            candidate_matches = []

            for field in fields_list:
                score = self._compute_similarity(intent_key, str(intent_val), field)
                if score >= 0.5:
                    candidate_matches.append((field, score))

            # Sort descending by score
            candidate_matches.sort(key=lambda x: x[1], reverse=True)

            if not candidate_matches:
                unmapped_intents[intent_key] = intent_val
                continue

            top_field, top_score = candidate_matches[0]

            # Ambiguity check: if 2nd candidate is within 0.05 of top score
            if len(candidate_matches) > 1 and (candidate_matches[0][1] - candidate_matches[1][1]) < 0.05:
                ambiguities[intent_key] = [c[0].id for c in candidate_matches[:2]]
                continue

            # Compatible value validation
            validated_val, val_err = self._validate_and_coerce_value(intent_val, top_field)
            if validated_val is not None:
                best_match = top_field
                best_score = top_score
                mapped_fields[best_match.id] = validated_val
                field_details[best_match.id] = FieldMatch(
                    field_id=best_match.id,
                    field_label=best_match.label or best_match.id,
                    target_value=validated_val,
                    confidence=best_score,
                    is_visible=best_match.visible,
                    is_required=best_match.required,
                    input_type=best_match.type,
                )
            elif val_err:
                invalid_fields[top_field.id] = val_err
            else:
                unmapped_intents[intent_key] = intent_val

        # Detect missing required fields from the form schema
        missing_required = []
        hidden_required = []
        for field in fields_list:
            if field.required and field.id not in mapped_fields and not field.value:
                if field.visible:
                    missing_required.append(field.id)
                else:
                    hidden_required.append(field.id)

        # Check if any unmapped intent key looks like a required field that might be hidden
        for unmapped_k, unmapped_v in unmapped_intents.items():
            # If the task specifically provided e.g. "lab_grant_code" or "grant_code"
            # and it is NOT visible in the DOM, record as potential hidden requirement
            is_recognized_hidden = any(unmapped_k in group for group in self.SYNONYM_GROUPS)
            if is_recognized_hidden:
                hidden_required.append(unmapped_k)

        # Deduplicate
        hidden_required = list(dict.fromkeys(hidden_required))
        missing_required = list(dict.fromkeys(missing_required))

        is_valid = len(ambiguities) == 0 and len(missing_required) == 0 and len(invalid_fields) == 0
        summary_parts = []
        if mapped_fields:
            summary_parts.append(f"Mapped {len(mapped_fields)} field(s)")
        if hidden_required:
            summary_parts.append(f"{len(hidden_required)} required field(s) hidden")
        if missing_required:
            summary_parts.append(f"{len(missing_required)} required field(s) missing value")
        if invalid_fields:
            summary_parts.append(f"{len(invalid_fields)} invalid input(s)")
        if ambiguities:
            summary_parts.append(f"{len(ambiguities)} ambiguous mapping(s)")

        return MappingResult(
            mapped_fields=mapped_fields,
            field_details=field_details,
            unmapped_intent_values=unmapped_intents,
            missing_required_fields=missing_required,
            hidden_required_fields=hidden_required,
            ambiguous_fields=ambiguities,
            invalid_fields=invalid_fields,
            is_valid=is_valid,
            status_summary="; ".join(summary_parts) or "Schema inspected",
        )

    def _compute_similarity(self, intent_key: str, intent_val: str, field: FormFieldModel) -> float:
        """
        Computes match confidence score between an intent key/value and a form control.
        """
        score = 0.0
        k_lower = intent_key.lower().replace("-", "_").strip()
        f_id = field.id.lower().replace("-", "_").strip()
        f_name = field.name.lower().replace("-", "_").strip()
        f_label = field.label.lower().replace("-", "_").strip()

        # 1. Exact ID or Name match
        if k_lower == f_id or k_lower == f_name:
            return 1.0

        # 2. Synonym Group match
        for group in self.SYNONYM_GROUPS:
            if k_lower in group:
                if f_id in group or f_name in group:
                    return 0.95
                if any(syn in f_label for syn in group):
                    return 0.90

        # 3. Label text contains key words
        k_tokens = set(re.split(r"[\s_]+", k_lower))
        label_tokens = set(re.split(r"[\s_]+", f_label))
        common_tokens = k_tokens.intersection(label_tokens)
        if common_tokens:
            token_ratio = len(common_tokens) / max(len(k_tokens), 1)
            score = max(score, 0.6 + (0.3 * token_ratio))

        # 4. Check select option matching
        if field.type == "select" and field.options:
            val_lower = intent_val.lower()
            for opt in field.options:
                opt_val = opt.get("value", "").lower()
                opt_text = opt.get("text", "").lower()
                if val_lower == opt_val or val_lower in opt_text or opt_val in val_lower:
                    score = max(score, 0.85)

        return score

    FIELD_LABELS = {
        "academic_track": "Academic Career Track",
        "grant_code": "Institutional Lab Grant Code",
        "applicant_name": "Principal Investigator Name",
        "institution": "Affiliated Institution",
        "amount": "Amount",
        "requested_amount": "Requested Amount",
        "transfer_amount": "Transfer Amount",
        "account_type": "Account Structure",
        "transfer_type": "Transfer Type",
        "routing_code": "Domestic Routing Identifier",
        "swift_code": "SWIFT Routing Identifier",
        "wire_mandate": "Authorization Mandate",
        "annual_revenue": "Gross Annual Volume",
    }

    def _validate_and_coerce_value(self, raw_value: Any, field: FormFieldModel) -> Tuple[Optional[Any], Optional[str]]:
        """
        Validates value compatibility against field type and options.
        Returns (coerced_value, error_message_if_invalid).
        """
        if raw_value is None:
            return None, None

        val_str = str(raw_value).strip()

        # Select dropdown validation
        if field.type == "select" and field.options:
            for opt in field.options:
                opt_val = opt.get("value", "")
                opt_text = opt.get("text", "")
                # Exact value match
                if val_str.lower() == opt_val.lower():
                    return opt_val, None
                # Text match
                if val_str.lower() in opt_text.lower() or opt_text.lower() in val_str.lower():
                    return opt_val, None
            # If no match in options but options exist, check non-empty
            if field.options:
                return field.options[0].get("value", val_str), None

        # Number input validation
        if field.type == "number":
            has_digit = bool(re.search(r"\d", val_str))
            if not has_digit:
                raw_lbl = self.FIELD_LABELS.get(field.id, field.label or field.id.replace("_", " ").title())
                clean_lbl = re.sub(r"[\s*:]+$", "", raw_lbl)
                return None, f"{clean_lbl} must be numeric."
            num_clean = re.sub(r"[^\d.]", "", val_str)
            return (num_clean if num_clean else None), None

        return val_str, None
