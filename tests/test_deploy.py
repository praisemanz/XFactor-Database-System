"""What a serverless host (Vercel) needs: an importable app, static files, TLS from a variable."""
import ssl
from pathlib import Path

from flask import Flask

from xfactor.db import connect_args

ROOT = Path(__file__).resolve().parents[1]


def test_root_entrypoint_exports_flask_app():
    from app import app
    assert isinstance(app, Flask)


def test_stylesheet_is_in_public_and_served_locally():
    from app import app
    assert (ROOT / "public" / "static" / "style.css").exists()
    response = app.test_client().get("/static/style.css")
    assert response.status_code == 200


def test_ca_certificate_can_come_from_a_variable(monkeypatch):
    monkeypatch.delenv("DB_SSL_CA", raising=False)
    pem = ssl.DER_cert_to_PEM_cert(ssl.create_default_context().get_ca_certs(binary_form=True)[0]) \
        if ssl.create_default_context().get_ca_certs() else None
    if pem is None:
        import certifi
        pem = Path(certifi.where()).read_text().split("-----END CERTIFICATE-----")[0] + "-----END CERTIFICATE-----\n"
        pem = pem[pem.index("-----BEGIN"):]
    monkeypatch.setenv("DB_SSL_CA_PEM", pem.replace("\n", "\\n"))  # pasted on one line
    context = connect_args()["ssl"]
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    assert len(context.get_ca_certs()) == 1


def test_env_example_holds_only_placeholders():
    """.env.example is public: real keys and passwords belong in .env."""
    for line in (ROOT / ".env.example").read_text().splitlines():
        name, _, value = line.partition("=")
        if name.endswith(("_KEY", "PASSWORD", "_PEM")) and value.strip():
            assert value.startswith(("YOUR_", "CHANGE_ME")), f"{name} in .env.example is not a placeholder"


def test_docs_hold_no_real_cloud_password():
    """Docs are public: the Aiven password belongs in the host's settings, never in a guide."""
    for path in (ROOT / "docs").glob("*.md"):
        assert "AVNS_" not in path.read_text(), f"{path.name} contains a real Aiven password"
