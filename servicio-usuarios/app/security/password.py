# Contraseñas con Argon2id, igual que en el usuario-service visto en clase.
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError

hasher = PasswordHasher(type=Type.ID)


def hash_password(password: str) -> str:
    return hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    if not password_hash.startswith("$argon2id$"):
        return False
    try:
        return hasher.verify(password_hash, password)
    except (InvalidHashError, VerificationError):
        return False
