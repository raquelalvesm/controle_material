from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import struct
import time
from urllib.parse import quote


def gerar_segredo_totp(num_bytes: int = 20) -> str:
    """Gera segredo Base32 compatível com Google/Microsoft Authenticator (RFC 6238)."""
    raw = secrets.token_bytes(num_bytes)
    return base64.b32encode(raw).decode("ascii").rstrip("=")


def gerar_uri_totp(secret: str, account_name: str, issuer: str = "PatrimonioOS-JFPI") -> str:
    label = quote(f"{issuer}:{account_name}")
    iss = quote(issuer)
    return f"otpauth://totp/{label}?secret={secret}&issuer={iss}&algorithm=SHA1&digits=6&period=30"


def _totp_at_counter(secret: str, counter: int, digits: int = 6) -> str:
    padded = secret.strip().upper()
    rem = len(padded) % 8
    if rem:
        padded += "=" * (8 - rem)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % (10**digits)
    return str(code_int).zfill(digits)


def gerar_codigo_totp_atual(secret: str, timestamp: float | None = None, step: int = 30) -> str:
    ts = int(time.time() if timestamp is None else timestamp)
    return _totp_at_counter(secret, ts // step)


def verificar_codigo_totp(
    secret: str,
    codigo: str,
    step: int = 30,
    valid_window: int = 1,
    timestamp: float | None = None,
) -> bool:
    """Valida código TOTP de 6 dígitos com tolerância de ±1 janela (30s)."""
    clean = re.sub(r"\D", "", (codigo or "").strip())
    if len(clean) != 6 or not secret:
        return False
    ts = int(time.time() if timestamp is None else timestamp)
    base_counter = ts // step
    for offset in range(-valid_window, valid_window + 1):
        expected = _totp_at_counter(secret, base_counter + offset)
        if hmac.compare_digest(clean, expected):
            return True
    return False
