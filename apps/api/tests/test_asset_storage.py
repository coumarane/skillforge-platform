from skillforge.challenges.storage import bucket_for, object_key, visibility_for


def test_confidential_kinds_use_the_confidential_bucket() -> None:
    assert visibility_for("solution") == "confidential"
    assert visibility_for("starter") == "public"
    assert bucket_for("test") != bucket_for("resource")
    key = object_key(organization_id="org", version_id="ver", visibility="confidential", asset_id="asset")
    assert key == "org/org/challenges/ver/confidential/asset"
    assert ".." not in key
