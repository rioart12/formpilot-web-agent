"""
URL Safety and Compatibility Validation Layer for FormPilot (Phase 13A).
Restricts navigation targets to safe schemes, prevents SSRF, and classifies page support.
"""

import ipaddress
import logging
import re
from enum import Enum
from typing import Dict, Any, Optional, Tuple
from urllib.parse import urlparse

logger = logging.getLogger("FormPilot.URLSafety")

class PageSupportLevel(str, Enum):
    SUPPORTED = "SUPPORTED"
    PARTIALLY_SUPPORTED = "PARTIALLY_SUPPORTED"
    UNSUPPORTED = "UNSUPPORTED"


class URLSafetyValidator:
    """
    Validates URL safety, enforces scheme policy, blocks SSRF vectors,
    and classifies target page feasibility for FormPilot automation.
    """

    ALLOWED_SCHEMES = {"http", "https"}
    BLOCKED_SCHEMES = {"file", "ftp", "gopher", "data", "javascript", "blob", "vbscript"}

    # Cloud metadata and link-local ranges forbidden
    BLOCKED_IPS = {
        ipaddress.ip_network("169.254.0.0/16"),   # AWS/GCP/Azure link-local metadata
        ipaddress.ip_network("0.0.0.0/8"),
        ipaddress.ip_network("240.0.0.0/4"),     # Reserved
    }

    # Known unsupported page indicators (payment gateways, aggressive bot blockers, CAPTCHA)
    UNSUPPORTED_PATTERNS = [
        r"checkout\.stripe\.com",
        r"paypal\.com\/cgi-bin\/webscr",
        r"recaptcha\/api",
        r"challenges\.cloudflare\.com",
        r"accounts\.google\.com",
        r"login\.microsoftonline\.com",
    ]

    def __init__(self, allow_local_dev: bool = True):
        self.allow_local_dev = allow_local_dev

    def validate_url(self, raw_url: str) -> Tuple[bool, str, Optional[str]]:
        """
        Validates the URL scheme, host, and port.
        Returns: (is_valid, normalized_url_or_error, reason_if_invalid)
        """
        if not raw_url or not isinstance(raw_url, str):
            return False, "", "Empty or non-string URL provided."

        cleaned = raw_url.strip()
        if not cleaned:
            return False, "", "URL cannot be blank."

        # Handle relative local forms if passed as /forms/... or /d...
        if cleaned.startswith("/forms/") or (cleaned.startswith("/") and cleaned.endswith(".html")):
            return True, cleaned, None

        # Handle local file URIs in development mode only if within authorized form directories
        if self.allow_local_dev and cleaned.lower().startswith("file:///"):
            lower = cleaned.lower()
            if any(forbidden in lower for forbidden in ["/etc/", "/windows/", "/system32/", "/proc/", "/sys/", "shadow", "passwd"]):
                return False, cleaned, "Prohibited system path in file URI."
            if "dynamic_form_bench" in lower or "/forms/" in lower or "repaired" in lower:
                return True, cleaned, None
            return False, cleaned, "File URI outside authorized development form directories."

        parsed = urlparse(cleaned)
        scheme = parsed.scheme.lower()

        if scheme in self.BLOCKED_SCHEMES:
            return False, cleaned, f"Prohibited URL scheme '{scheme}'. Only HTTP and HTTPS are permitted."

        if scheme not in self.ALLOWED_SCHEMES:
            return False, cleaned, f"Unsupported scheme '{scheme}'. Expected 'http' or 'https'."

        hostname = parsed.hostname
        if not hostname:
            return False, cleaned, "URL missing valid hostname."

        # Host checks
        hostname_lower = hostname.lower()

        # Check for blocked metadata hosts
        if hostname_lower in {"169.254.169.254", "metadata.google.internal", "instance-data"}:
            return False, cleaned, "Forbidden cloud metadata host."

        # Local development check
        is_local = hostname_lower in {"localhost", "127.0.0.1", "::1"}
        if is_local:
            if not self.allow_local_dev:
                return False, cleaned, "Local host targets are restricted in production mode."
            return True, cleaned, None

        # Check if hostname is an IP literal
        try:
            ip_obj = ipaddress.ip_address(hostname_lower)
            for blocked_net in self.BLOCKED_IPS:
                if ip_obj in blocked_net:
                    return False, cleaned, f"IP address {hostname_lower} falls within a restricted network range."
        except ValueError:
            # Domain name, not IP literal
            pass

        # Check unsupported URL patterns (payment, login wall)
        for pattern in self.UNSUPPORTED_PATTERNS:
            if re.search(pattern, cleaned, re.IGNORECASE):
                return False, cleaned, "Target URL matches an unsupported authentication or payment gateway service."

        return True, cleaned, None

    def classify_page_content(self, html_snippet: str, page_title: str = "") -> Tuple[PageSupportLevel, str]:
        """
        Examines DOM content or page title to classify support tier.
        """
        lower_html = html_snippet.lower()
        lower_title = page_title.lower()

        # Check for CAPTCHA markers
        if "g-recaptcha" in lower_html or "h-captcha" in lower_html or "cf-turnstile" in lower_html or "captcha" in lower_title:
            return PageSupportLevel.UNSUPPORTED, "Page requires CAPTCHA verification, which cannot be solved autonomously."

        # Check for payment or financial forms
        if "stripe-element" in lower_html or "card-number" in lower_html or "cvv" in lower_html or "checkout" in lower_title:
            return PageSupportLevel.UNSUPPORTED, "Page contains payment card inputs or financial checkout mechanisms."

        # Check for complex iframes
        if "<iframe" in lower_html and "form" not in lower_html:
            return PageSupportLevel.PARTIALLY_SUPPORTED, "Page embeds external frame content. Some form controls may require frame navigation."

        # Standard forms check
        if "<form" in lower_html or "<input" in lower_html or "<select" in lower_html:
            return PageSupportLevel.SUPPORTED, "Standard HTML form controls detected."

        return PageSupportLevel.PARTIALLY_SUPPORTED, "No standard HTML form tag detected; evaluating loose interactive inputs."
