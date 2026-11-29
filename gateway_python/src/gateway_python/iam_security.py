import hashlib
import hmac
import secrets
from pwdlib import PasswordHash

password_hasher = PasswordHash.recommended()

def hash_password(plain: str) -> str:
    return password_hasher.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return password_hasher.verify(plain, hashed)


def generate_pat(owner_type: str) -> tuple[str, str, str]:
    """
    Returns (full_plaintext_token, key_prefix, sha256_hashed_secret).
    Format: sieve_<usr|sp>_<8-char-prefix>_<32-byte-urlsafe-secret>
    """
    tag = "usr" if owner_type == "user" else "sp"
    prefix = secrets.token_hex(4)          # 8 hex chars
    secret = secrets.token_urlsafe(32)     # 256 bits of entropy
    full_token = f"sieve_{tag}_{prefix}_{secret}"
    hashed = hashlib.sha256(secret.encode("utf-8")).hexdigest()
    return full_token, prefix, hashed


def verify_pat_secret(raw_secret: str, stored_hash: str) -> bool:
    computed = hashlib.sha256(raw_secret.encode("utf-8")).hexdigest()
    return hmac.compare_digest(computed, stored_hash)