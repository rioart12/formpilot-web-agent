"""
Privacy Firewall for LLM Gateway (Step 19 Part E).
Sanitizes outbound prompts and context before transmission to any remote LLM.
Prevents leakage of passwords, tokens, API keys, cookies, and sensitive filesystem paths.
"""

import logging
from pathlib import Path
import re
from typing import Any, Dict, List, Union

logger = logging.getLogger("PCA.PrivacyFirewall")


class PrivacyFirewall:
    """
    Sanitizes user prompt and context data before transmission to external LLMs.
    Guarantees that credentials, session secrets, and private directories are scrubbed.
    """

    # Secret pattern matchers
    SECRET_PATTERNS = [
        # Bearer tokens and generic API keys
        (re.compile(r"(?i)(?:bearer\s+[a-zA-Z0-9_\-\.]{16,})"), "[REDACTED_AUTH_BEARER]"),
        (re.compile(r"(?i)(?:api[_\-]?key\s*[:=]\s*['\"]?[a-zA-Z0-9_\-]{16,}['\"]?)"), "api_key=[REDACTED_API_KEY]"),
        (re.compile(r"(?i)(?:sk-[a-zA-Z0-9_\-]{16,})"), "[REDACTED_OPENAI_KEY]"),
        # Passwords in query strings or JSON-like text
        (re.compile(r"(?i)(?:password|passwd|secret)\s*[:=]\s*['\"][^'\"]+['\"]"), 'password="[REDACTED_PASSWORD]"'),
        # Private key blocks
        (re.compile(r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----[\s\S]*?-----END (?:RSA |EC )?PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
        # Cookies and session secrets
        (re.compile(r"(?i)(?:cookie|session[_\-]?id|token)\s*[:=]\s*['\"][^'\"]{10,}['\"]"), 'token="[REDACTED_TOKEN]"'),
    ]

    # Sensitive path patterns
    SENSITIVE_PATH_PATTERNS = [
        (re.compile(r"[a-zA-Z]:\\(?:Windows|Program Files|Program Files \(x86\))\\[^\s'\"]*", re.IGNORECASE), "[SYSTEM_DIRECTORY]"),
        (re.compile(r"[a-zA-Z]:\\Users\\[^\\]+\\(?:\.ssh|\.aws|\.gnupg|\.azure)\\[^\s'\"]*", re.IGNORECASE), "[CREDENTIAL_DIRECTORY]"),
        (re.compile(r"[a-zA-Z]:\\Users\\[^\\]+\\AppData\\[^\s'\"]*", re.IGNORECASE), "[APP_DATA_DIRECTORY]"),
    ]

    # Disallowed context keys that should never be sent to remote LLM
    DISALLOWED_KEYS = {
        "api_key", "password", "token", "auth", "authorization",
        "secret", "private_key", "cookie", "cookies", "credentials",
        "session_secrets", "chrome_cookies", "profile_logins",
    }

    @classmethod
    def sanitize_text(cls, text: str) -> str:
        """Scrubs secrets and sensitive paths from raw text strings."""
        if not text:
            return ""

        sanitized = text
        for pattern, replacement in cls.SECRET_PATTERNS:
            sanitized = pattern.sub(replacement, sanitized)

        for pattern, replacement in cls.SENSITIVE_PATH_PATTERNS:
            sanitized = pattern.sub(replacement, sanitized)

        return sanitized

    @classmethod
    def sanitize_context(cls, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Recursively sanitizes context dictionary, stripping disallowed keys
        and scrubbed values.
        """
        if not context:
            return {}

        clean: Dict[str, Any] = {}
        for k, v in context.items():
            k_lower = str(k).lower().strip()
            if any(dis in k_lower for dis in cls.DISALLOWED_KEYS):
                logger.debug("Stripped sensitive key from LLM context: %s", k)
                continue

            clean[k] = cls._sanitize_value(v)

        return clean

    @classmethod
    def _sanitize_value(cls, val: Any) -> Any:
        if isinstance(val, str):
            return cls.sanitize_text(val)
        elif isinstance(val, dict):
            return cls.sanitize_context(val)
        elif isinstance(val, (list, tuple)):
            return [cls._sanitize_value(item) for item in val]
        elif isinstance(val, (int, float, bool)) or val is None:
            return val
        else:
            return cls.sanitize_text(str(val))
