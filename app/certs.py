from __future__ import annotations

import ipaddress
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

BASE_DIR = Path(__file__).resolve().parent.parent
CERT_DIR = BASE_DIR / "certs"
CERT_FILE = CERT_DIR / "cert.pem"
KEY_FILE = CERT_DIR / "key.pem"
CUSTOM_DOMAIN = "almoxarifadoartemisia.com"


def get_local_ips() -> list[str]:
    """Discover active non-loopback IPv4 addresses for this machine."""
    found: list[str] = []

    # Primary outbound interface IP (does not send network packets)
    for target in (("10.255.255.255", 1), ("8.8.8.8", 80)):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(target)
                ip = s.getsockname()[0]
                if ip and not ip.startswith("127.") and ip not in found:
                    found.append(ip)
        except OSError:
            pass

    # All IPv4 addresses bound to hostname
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127.") and not ip.startswith("169.254.") and ip not in found:
                found.append(ip)
    except OSError:
        pass

    return found


def _cert_matches_targets(cert_path: Path, expected_ips: list[str], expected_dns: list[str]) -> bool:
    if not cert_path.exists():
        return False
    try:
        cert = x509.load_pem_x509_certificate(cert_path.read_bytes())
        now = datetime.now(timezone.utc)
        not_after = cert.not_valid_after_utc
        if not_after < now + timedelta(days=7):
            return False
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        cert_ips = {str(ip) for ip in san.get_values_for_type(x509.IPAddress)}
        cert_dns = {d.lower() for d in san.get_values_for_type(x509.DNSName)}
        return all(ip in cert_ips for ip in expected_ips) and all(
            d.lower() in cert_dns for d in expected_dns
        )
    except Exception:
        return False


def ensure_self_signed_cert() -> tuple[Path, Path]:
    """Create or refresh a self-signed TLS certificate valid for localhost, custom domain and LAN IPs."""
    CERT_DIR.mkdir(parents=True, exist_ok=True)
    lan_ips = get_local_ips()
    required_ips = ["127.0.0.1", *lan_ips]
    required_dns = ["localhost", CUSTOM_DOMAIN, f"www.{CUSTOM_DOMAIN}"]

    if (
        CERT_FILE.exists()
        and KEY_FILE.exists()
        and _cert_matches_targets(CERT_FILE, required_ips, required_dns)
    ):
        return CERT_FILE, KEY_FILE

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    hostname = socket.gethostname()
    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, CUSTOM_DOMAIN),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Artemisia Papelaria Alternativa"),
        ]
    )

    san_entries: list[x509.GeneralName] = [
        x509.DNSName("localhost"),
        x509.DNSName(CUSTOM_DOMAIN),
        x509.DNSName(f"www.{CUSTOM_DOMAIN}"),
    ]
    if hostname:
        san_entries.append(x509.DNSName(hostname))
        san_entries.append(x509.DNSName(f"{hostname}.local"))

    seen_ips: set[str] = set()
    for ip_str in required_ips:
        if ip_str in seen_ips:
            continue
        seen_ips.add(ip_str)
        try:
            san_entries.append(x509.IPAddress(ipaddress.ip_address(ip_str)))
        except ValueError:
            pass

    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=825))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=True,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),
            critical=False,
        )
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .sign(key, hashes.SHA256())
    )

    KEY_FILE.write_bytes(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    CERT_FILE.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return CERT_FILE, KEY_FILE
