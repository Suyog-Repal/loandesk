"""Stands in for Google: signs ID tokens with a throwaway key and serves its certificate. LoanDesk's own checks are the real ones."""

import json
import time
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from types import SimpleNamespace

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from google.auth import crypt, jwt

CLIENT = "test-client.apps.googleusercontent.com"


@lru_cache
def key(name):
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(private.public_key()).serial_number(1)
        .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1)).sign(private, hashes.SHA256()))
    pem = private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption())
    return crypt.RSASigner.from_string(pem, "k1"), certificate.public_bytes(serialization.Encoding.PEM).decode()


def certificates(url, **_):
    return SimpleNamespace(status=200, headers={}, data=json.dumps({"k1": key("google")[1]}).encode())


def token(nonce, sub="1001", signed_by="google", **changes):
    now = int(time.time())
    claims = {
        "iss": "https://accounts.google.com", "aud": CLIENT, "sub": sub, "email": f"officer{sub}@example.com", "email_verified": True,
        "name": f"Officer {sub}", "nonce": nonce, "iat": now, "exp": now + 3600, **changes}
    return jwt.encode(key(signed_by)[0], {k: v for k, v in claims.items() if v is not None}).decode()
