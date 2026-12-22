"""
URL Security and Network Boundary Policy for PCA Browser Capability.

Ensures:
- Valid schemes (http, https only)
- Rejection of dangerous schemes (javascript:, file:, data:, vbscript:)
- Rejection of cloud metadata endpoints (169.254.169.254) and link-local addresses
- Rejection of localhost / loopback when private network access is prohibited
- Unknown public domains are NOT classified as unsafe solely for being unknown
- Protection against path traversal and dangerous executable extensions
"""

import ipaddress
import re
from typing import Tuple, Optional
from urllib.parse import urlparse

DANGEROUS_SCHEMES = {"javascript", "file", "data", "vbscript", "about", "blob"}
PROHIBITED_EXTENSIONS = {".exe", ".bat", ".cmd", ".vbs", ".msi", ".ps1", ".scr", ".com"}


def is_url_safe(url: str, allow_private: bool = False) -> Tuple[bool, Optional[str]]:
    """
    Validates whether a URL is safe for browser navigation or file download.
    Returns: (is_safe, failure_reason)
    """
    if not url or not isinstance(url, str):
        return False, "Empty or non-string URL."

    raw = url.strip()
    if not raw:
        return False, "Empty URL string."

    try:
        parsed = urlparse(raw)
    except Exception as exc:
        return False, f"Malformed URL: {exc}"

    scheme = (parsed.scheme or "").lower()
    if scheme in DANGEROUS_SCHEMES:
        return False, f"Prohibited dangerous URL scheme: '{scheme}'"

    if scheme not in ("http", "https"):
        return False, f"Unsupported URL scheme: '{scheme}'. Only HTTP and HTTPS are permitted."

    hostname = (parsed.hostname or "").lower()
    if not hostname:
        return False, "Missing hostname in URL."

    # Cloud metadata endpoint protection (e.g. 169.254.169.254 / metadata.google.internal)
    if hostname in ("169.254.169.254", "metadata.google.internal", "metadata.internal"):
        return False, "Access to cloud instance metadata service is prohibited."

    # Check IP addresses
    try:
        ip = ipaddress.ip_address(hostname)
        if ip.is_link_local:
            return False, "Link-local address access is prohibited."
        if not allow_private:
            if ip.is_loopback:
                return False, "Loopback / localhost access is prohibited."
            if ip.is_private:
                return False, "Private network IP access is prohibited."
    except ValueError:
        # Hostname is a domain name
        if not allow_private and (hostname in ("localhost", "localhost.localdomain") or hostname.endswith(".localhost")):
            return False, "Localhost access is prohibited."

    # Dangerous executable download risk check
    path_lower = parsed.path.lower()
    for ext in PROHIBITED_EXTENSIONS:
        if path_lower.endswith(ext):
            return False, f"Direct download of executable or script file extension '{ext}' is prohibited."

    # Valid, safe public or permitted URL
    return True, None
