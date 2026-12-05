from app.services.citation_service import _public_hostname


def test_citation_verifier_blocks_local_and_private_hosts() -> None:
    assert _public_hostname("http://localhost/report") is False
    assert _public_hostname("http://127.0.0.1/report") is False
    assert _public_hostname("http://10.0.0.8/report") is False
