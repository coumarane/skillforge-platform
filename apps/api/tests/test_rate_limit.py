from skillforge.ids import hash_secret
from skillforge.rate_limit import client_ip


def test_rate_limit_keys_hash_the_material():
    assert hash_secret("203.0.113.10") != "203.0.113.10"
    assert client_ip(None) == "unknown"
