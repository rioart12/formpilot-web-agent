"""
Form and Page Inspector for FormPilot (Phase 13A).
Extracts a normalized internal representation of visible and hidden form controls from the live Playwright DOM.
"""

import logging
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from playwright.async_api import Page

logger = logging.getLogger("FormPilot.Inspector")


class FormFieldModel(BaseModel):
    id: str
    name: str = ""
    label: str = ""
    type: str = "text"
    value: str = ""
    options: List[Dict[str, str]] = Field(default_factory=list)
    required: bool = False
    visible: bool = True
    enabled: bool = True
    nearby_text: str = ""
    form_id: Optional[str] = None
    tag: str = "input"


class FormModel(BaseModel):
    id: str
    name: str = ""
    action: str = ""
    method: str = "get"
    fields: List[str] = Field(default_factory=list)


class ActionModel(BaseModel):
    id: str
    text: str = ""
    type: str = "button"
    form_id: Optional[str] = None


class PageFormSchema(BaseModel):
    page_url: str
    page_title: str
    forms: List[FormModel] = Field(default_factory=list)
    fields: List[FormFieldModel] = Field(default_factory=list)
    actions: List[ActionModel] = Field(default_factory=list)


class FormInspector:
    """
    Inspects live web pages using Playwright to construct normalized form schemas.
    Resolves human-readable labels, element visibility, and interactive state.
    """

    EXTRACTOR_JS = """
    (() => {
        function isVisible(el) {
            if (!el) return false;
            const style = window.getComputedStyle(el);
            if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') return false;
            const rect = el.getBoundingClientRect();
            return rect.width > 0 && rect.height > 0;
        }

        function findLabel(el) {
            // 1. Explicit label with for attribute
            if (el.id) {
                const lbl = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
                if (lbl && lbl.innerText.trim()) return lbl.innerText.trim();
            }
            // 2. Ancestor label
            const parentLabel = el.closest('label');
            if (parentLabel && parentLabel.innerText.trim()) {
                const clone = parentLabel.cloneNode(true);
                const inputs = clone.querySelectorAll('input, select, textarea');
                inputs.forEach(i => i.remove());
                const txt = clone.innerText.trim();
                if (txt) return txt;
            }
            // 3. aria-label or aria-labelledby
            const ariaLabel = el.getAttribute('aria-label');
            if (ariaLabel && ariaLabel.trim()) return ariaLabel.trim();
            const ariaId = el.getAttribute('aria-labelledby');
            if (ariaId) {
                const ariaEl = document.getElementById(ariaId);
                if (ariaEl && ariaEl.innerText.trim()) return ariaEl.innerText.trim();
            }
            // 4. placeholder
            const placeholder = el.getAttribute('placeholder');
            if (placeholder && placeholder.trim()) return placeholder.trim();

            // 5. Preceding sibling label or text
            let prev = el.previousElementSibling;
            while (prev) {
                if (prev.tagName.toLowerCase() === 'label' && prev.innerText.trim()) {
                    return prev.innerText.trim();
                }
                prev = prev.previousElementSibling;
            }
            // 6. Name or id fallback
            return el.name || el.id || '';
        }

        function getNearbyText(el) {
            const parent = el.parentElement;
            if (!parent) return '';
            const text = parent.innerText || '';
            return text.substring(0, 100).trim();
        }

        const forms = [];
        const fields = [];
        const actions = [];

        // Scan forms
        document.querySelectorAll('form').forEach((f, idx) => {
            const fid = f.id || `form_${idx}`;
            forms.push({
                id: fid,
                name: f.getAttribute('name') || '',
                action: f.getAttribute('action') || '',
                method: (f.getAttribute('method') || 'get').toLowerCase(),
                fields: []
            });
        });

        // Scan inputs, selects, textareas
        const controls = document.querySelectorAll('input, select, textarea');
        controls.forEach((el, idx) => {
            const tag = el.tagName.toLowerCase();
            const type = (el.getAttribute('type') || (tag === 'select' ? 'select' : tag === 'textarea' ? 'textarea' : 'text')).toLowerCase();
            
            // Buttons are actions, not input fields
            if (type === 'submit' || type === 'button' || type === 'reset' || tag === 'button') {
                return;
            }

            const id = el.id || el.name || `field_${idx}`;
            const parentForm = el.closest('form');
            const formId = parentForm ? (parentForm.id || 'default_form') : null;

            let options = [];
            if (tag === 'select') {
                el.querySelectorAll('option').forEach(opt => {
                    options.push({
                        value: opt.value,
                        text: opt.innerText.trim()
                    });
                });
            }

            const visible = isVisible(el);
            const labelText = findLabel(el);
            const req = el.required || el.getAttribute('aria-required') === 'true' || el.hasAttribute('required') || labelText.includes('*') || labelText.toLowerCase().includes('required');
            const dis = el.disabled || el.getAttribute('aria-disabled') === 'true';

            fields.push({
                id: id,
                name: el.name || '',
                label: labelText,
                type: type,
                value: el.value || '',
                options: options,
                required: req,
                visible: visible,
                enabled: !dis,
                nearby_text: getNearbyText(el),
                form_id: formId,
                tag: tag
            });
        });

        // Scan action buttons
        document.querySelectorAll('button, input[type="submit"], input[type="button"], a.btn').forEach((btn, idx) => {
            const bid = btn.id || `btn_${idx}`;
            const parentForm = btn.closest('form');
            actions.push({
                id: bid,
                text: btn.innerText.trim() || btn.getAttribute('value') || 'Submit',
                type: btn.getAttribute('type') || 'button',
                form_id: parentForm ? (parentForm.id || 'default_form') : null
            });
        });

        return {
            page_url: window.location.href,
            page_title: document.title || '',
            forms: forms,
            fields: fields,
            actions: actions
        };
    })()
    """

    @classmethod
    async def inspect_page(cls, page: Page) -> PageFormSchema:
        """
        Executes client-side inspection script and returns structured PageFormSchema.
        """
        try:
            raw_data = await page.evaluate(cls.EXTRACTOR_JS)
            return PageFormSchema(**raw_data)
        except Exception as e:
            logger.error(f"Error inspecting page DOM: {e}")
            title = await page.title() if page else "Unknown"
            url = page.url if page else ""
            return PageFormSchema(page_url=url, page_title=title, forms=[], fields=[], actions=[])
