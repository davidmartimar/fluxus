"""
API keys at rest, encrypted with Windows DPAPI (CryptProtectData).

Only the same Windows user, on the same PC, can decrypt what protect() returns,
so prefs.json never holds a key in plain text and a copied prefs.json is useless
elsewhere. Standard library only (ctypes).
"""

from __future__ import annotations

import base64
import ctypes
import sys
from ctypes import wintypes

_ENTROPY = b"FLUXUS api key"        # extra input: other apps' DPAPI blobs don't match


class SecretError(Exception):
    """The key couldn't be encrypted or decrypted (another user/PC, corrupt data)."""


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> _Blob:
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))


def _take(blob: _Blob) -> bytes:
    try:
        return ctypes.string_at(blob.pbData, blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob.pbData)


def protect(secret: str) -> str:
    """Encrypt `secret` for the current Windows user → base64 text for prefs.json."""
    if sys.platform != "win32":
        raise SecretError("encrypted storage needs Windows")
    out = _Blob()
    entropy = _blob(_ENTROPY)
    if not ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(_blob(secret.encode("utf-8"))), None, ctypes.byref(entropy),
            None, None, 0x1, ctypes.byref(out)):         # CRYPTPROTECT_UI_FORBIDDEN
        raise SecretError(f"CryptProtectData failed ({ctypes.GetLastError()})")
    return base64.b64encode(_take(out)).decode("ascii")


def unprotect(stored: str) -> str:
    """The secret protect() encrypted (raises SecretError)."""
    if sys.platform != "win32":
        raise SecretError("encrypted storage needs Windows")
    try:
        raw = base64.b64decode(stored.encode("ascii"), validate=True)
    except (ValueError, UnicodeError) as exc:
        raise SecretError("not an encrypted key") from exc
    out = _Blob()
    entropy = _blob(_ENTROPY)
    if not ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(_blob(raw)), None, ctypes.byref(entropy),
            None, None, 0x1, ctypes.byref(out)):
        raise SecretError(f"CryptUnprotectData failed ({ctypes.GetLastError()})")
    return _take(out).decode("utf-8")
