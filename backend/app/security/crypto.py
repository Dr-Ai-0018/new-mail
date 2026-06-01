"""AES-256-GCM 加解密 — 用于 app-password 存储"""

import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import settings


def _get_key() -> bytes:
    key_material = settings.aes_key.encode("utf-8")
    if len(key_material) < 32:
        raise ValueError(f"AES key 原始材料至少 32 字节，当前 {len(key_material)} 字节")
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"kb-mail/app-password",
    ).derive(key_material)


def encrypt(plaintext: str) -> bytes:
    """加密字符串，返回 nonce(12) + ciphertext"""
    key = _get_key()
    nonce = os.urandom(12)
    aesgcm = AESGCM(key)
    ciphertext = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), None)
    return nonce + ciphertext


def decrypt(data: bytes) -> str:
    """解密 nonce(12) + ciphertext，返回原始字符串"""
    key = _get_key()
    nonce = data[:12]
    ciphertext = data[12:]
    aesgcm = AESGCM(key)
    return aesgcm.decrypt(nonce, ciphertext, None).decode("utf-8")
