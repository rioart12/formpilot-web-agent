"""
Playwright-based Deterministic State Extractor
Extracts sanitized observable form state O_t = <V_t, R_t, E_t, C_t, X_t, Q_t, D_t>
"""

import time
from typing import Dict, List, Any
from playwright.async_api import Page

from asd_agent.state.models import FormFieldState, FormObservation


EXTRACT_STATE_JS = """
() => {
  const fields = {};
  const alerts = [];

  // Helper to check computed visibility of an element and its ancestors
  function isElementVisible(el) {
    if (!el) return false;
    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') {
      return false;
    }
    const rect = el.getBoundingClientRect();
    if (rect.width === 0 && rect.height === 0) {
      return false;
    }
    // Check parents
    let parent = el.parentElement;
    while (parent && parent !== document.body) {
      const pStyle = window.getComputedStyle(parent);
      if (pStyle.display === 'none' || pStyle.visibility === 'hidden') {
        return false;
      }
      parent = parent.parentElement;
    }
    return true;
  }

  // Find all form controls
  const controls = document.querySelectorAll('input, select, textarea, button');
  controls.forEach((el) => {
    // Skip submit buttons from field state, or keep them with role=button
    const tag = el.tagName.toLowerCase();
    const type = (el.getAttribute('type') || '').toLowerCase();
    const id = el.id || el.name || el.getAttribute('data-testid') || '';
    if (!id && type === 'submit') return;

    const fieldId = id || (tag + '_' + Math.random().toString(36).substr(2, 6));
    
    // Label resolution
    let labelText = '';
    if (el.id) {
      const lbl = document.querySelector(`label[for="${el.id}"]`);
      if (lbl) labelText = lbl.innerText.trim();
    }
    if (!labelText && el.closest('label')) {
      labelText = el.closest('label').innerText.trim();
    }
    if (!labelText) {
      labelText = el.getAttribute('aria-label') || el.getAttribute('placeholder') || '';
    }

    const isVisible = isElementVisible(el);
    const isEnabled = !el.disabled && el.getAttribute('aria-disabled') !== 'true';
    const isRequired = !!el.required || el.getAttribute('aria-required') === 'true';
    
    // Current value
    let val = '';
    if (type === 'checkbox' || type === 'radio') {
      val = el.checked ? (el.value || 'on') : '';
    } else {
      val = el.value || '';
    }

    // Available options for select
    const options = [];
    if (tag === 'select') {
      for (const opt of el.options) {
        if (!opt.disabled) {
          options.push(opt.value);
        }
      }
    }

    fields[fieldId] = {
      field_id: fieldId,
      tag: tag,
      role: el.getAttribute('role') || (type ? type : tag),
      label: labelText,
      visible: isVisible,
      enabled: isEnabled,
      required: isRequired,
      value: val,
      options: options,
      validation_message: el.validationMessage || '',
      selector: el.id ? `#${el.id}` : (el.name ? `[name="${el.name}"]` : tag)
    };
  });

  // Extract visible alert/validation/status banners
  const alertEls = document.querySelectorAll('[role="alert"], [aria-live], .alert-banner, .error-message, .success-msg, [id*="status"], [id*="alert"]');
  alertEls.forEach((el) => {
    if (isElementVisible(el)) {
      const text = el.innerText.trim();
      if (text && !alerts.includes(text)) alerts.push(text);
    }
  });

  return {
    fields: fields,
    alerts: alerts
  };
}
"""


class StateExtractor:
    """Extracts deterministic form state from a Playwright Page."""

    @staticmethod
    async def extract_observation(page: Page) -> FormObservation:
        raw_data = await page.evaluate(EXTRACT_STATE_JS)
        fields_dict: Dict[str, FormFieldState] = {}
        for fid, f_raw in raw_data["fields"].items():
            fields_dict[fid] = FormFieldState(**f_raw)

        return FormObservation(
            url=page.url,
            fields=fields_dict,
            active_alerts=raw_data["alerts"],
            timestamp=time.time(),
        )
