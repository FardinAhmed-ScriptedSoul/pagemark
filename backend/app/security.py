from __future__ import annotations

import hashlib
import re
import secrets
from pathlib import PurePath

OWNER_COOKIE = "pagemark_owner"


def new_owner_token() -> str:
    return secrets.token_urlsafe(32)


def owner_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_id() -> str:
    return secrets.token_urlsafe(18)


def safe_display_filename(filename: str) -> str:
    name = PurePath(filename.replace("\\", "/")).name
    name = "".join(char for char in name if char.isprintable() and char not in "\r\n")
    name = re.sub(r"[^A-Za-z0-9._ ()\-\u0080-\uffff]", "_", name).strip(" .")
    return (name or "document.pdf")[:120]
