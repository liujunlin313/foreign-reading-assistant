"""Password verifiers shared by the web service and the offline setup command."""
import hashlib
import hmac
import secrets


def password_hash(value: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    key = hashlib.scrypt(value.encode("utf-8"), salt=salt, n=32768, r=8, p=1, maxmem=67108864)
    return salt.hex() + "." + key.hex()


def matches(secret: str, encoded: str) -> bool:
    return hmac.compare_digest(encoded, password_hash(secret, bytes.fromhex(encoded.split(".")[0])))
