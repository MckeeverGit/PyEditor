"""Keeps passwords, API keys and other secrets from leaving PyEditor by accident.

Used before anything is sent to Claude (the open file, your selection, the Output
panel, crash details, your learning notes and what you type), before Git output is
shown, and by the live-preview web server.

Two tools:
- is_secret_file(path): files that normally hold secrets (.env, SSH keys, ...).
  Their contents are never sent to Claude or served by the preview.
- redact(text): hides secret-looking values (API keys, tokens, private keys,
  password = "..." lines, passwords inside web addresses) and says how many it hid.
"""
import fnmatch
import os
import re

HIDDEN = "[hidden by PyEditor]"

# File names (compared in lower case) that are for secrets. Matched against the
# file's own name, so "notes/.env.local" and "~/.ssh/id_ed25519" both count.
SECRET_FILE_PATTERNS = (
    ".env", ".env.*", "*.env", ".envrc",
    "id_rsa", "id_rsa.*", "id_dsa", "id_dsa.*", "id_ecdsa", "id_ecdsa.*",
    "id_ed25519", "id_ed25519.*", "*.pem", "*.key", "*.p12", "*.pfx", "*.jks",
    "*.keystore", "*.kdbx", "*.gpg", "*.asc", "*.ovpn",
    ".netrc", "_netrc", ".npmrc", ".pypirc", ".pgpass", ".git-credentials",
    "credentials", "credentials.*", "*credentials*.json", "*secret*", "*secrets*",
    "service-account*.json", "client_secret*.json", "known_hosts", "authorized_keys",
    "htpasswd", ".htpasswd", "shadow", "*.token", "token.json", "*.tfvars", "*.tfstate",
)
# Folders whose contents are secret (any file inside them counts).
SECRET_DIRS = {".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".password-store",
               "keyrings", ".git"}


def is_secret_file(path):
    """True for files that usually hold secrets, judged by name and folder."""
    if not path:
        return False
    norm = os.path.normpath(os.path.expanduser(str(path)))
    parts = [p.lower() for p in norm.split(os.sep) if p]
    if any(p in SECRET_DIRS for p in parts[:-1]):
        return True
    name = parts[-1] if parts else ""
    return any(fnmatch.fnmatchcase(name, pat) for pat in SECRET_FILE_PATTERNS)


# --------------------------------------------------------------------- redaction
_KEY_NAMES = (r"pass(?:word|wd|phrase)?|pwd|secret|api[_-]?key|apikey|access[_-]?key"
              r"|secret[_-]?key|private[_-]?key|client[_-]?secret|auth[_-]?token|token"
              r"|bearer|credentials?")

_PATTERNS = [
    # whole private key blocks
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)"),
    # well-known key and token formats
    re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{10,}"),                    # Anthropic
    re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{20,}"),              # OpenAI and similar
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}"),      # GitHub
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bglpat-[A-Za-z0-9_\-]{20,}"),                     # GitLab
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),                   # AWS access key id
    re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),                      # Google API key
    re.compile(r"\bxox[abposr]-[A-Za-z0-9\-]{10,}"),                # Slack
    re.compile(r"\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}"),   # Stripe
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),  # JWT
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/\-]{20,}=*"),
]
# password = "hunter2", "api_key": "abc", API_TOKEN='x' ... (keeps the name, hides the value)
_ASSIGN = re.compile(r"(?i)((?:\b|_)(?:" + _KEY_NAMES + r")\w*['\"]?\s*[:=]\s*)(['\"])([^'\"\n]{4,})\2")
# KEY=value lines as in .env files: SECRET_KEY=abc123 (no quotes)
_ENV_LINE = re.compile(r"(?m)^(\s*(?:export\s+)?[A-Z0-9_]*(?:PASSWORD|PASSWD|SECRET|TOKEN|API_?KEY|ACCESS_KEY|PRIVATE_KEY|CREDENTIALS?)[A-Z0-9_]*\s*=\s*)([^\s'\"#][^\s#]{3,})")
# https://user:password@host
_URL_CREDS = re.compile(r"(?i)\b([a-z][a-z0-9+.\-]*://[^/\s:@]+:)([^/\s@]+)(@)")


def redact(text):
    """Return (text with secrets hidden, how many were hidden)."""
    if not text:
        return text, 0
    count = 0

    def hide(m):
        nonlocal count
        count += 1
        return HIDDEN

    for pat in _PATTERNS:
        text = pat.sub(hide, text)

    def hide_value(m):
        nonlocal count
        if HIDDEN in m.group(3):
            return m.group(0)
        count += 1
        return m.group(1) + m.group(2) + HIDDEN + m.group(2)
    text = _ASSIGN.sub(hide_value, text)

    def hide_env(m):
        nonlocal count
        if HIDDEN in m.group(2):
            return m.group(0)
        count += 1
        return m.group(1) + HIDDEN
    text = _ENV_LINE.sub(hide_env, text)

    def hide_url(m):
        nonlocal count
        count += 1
        return m.group(1) + HIDDEN + m.group(3)
    text = _URL_CREDS.sub(hide_url, text)
    return text, count


def redact_text(text):
    """Like redact(), but returns only the text."""
    return redact(text)[0]


def hide_url_passwords(text):
    """Hide only passwords and tokens inside web addresses (https://user:TOKEN@host)."""
    return _URL_CREDS.sub(lambda m: m.group(1) + HIDDEN + m.group(3), text or "")
