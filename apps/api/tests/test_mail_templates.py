"""Mail templates include the organization name and omit secrets."""

from skillforge.notifications.templates import invitation, report_published


def test_invitation_template_includes_organization_name_and_link() -> None:
    subject, body = invitation(
        organization_name="Acme Engineering",
        assessment_title="Screening",
        link="http://127.0.0.1/exam/invite?token=example",
        retention_days=180,
        privacy_notice_url="https://acme.example/privacy",
    )
    assert "Acme Engineering" in subject
    assert "Acme Engineering" in body
    assert "Screening" in body
    assert "will be scored" in body
    assert "180 days" in body
    assert "https://acme.example/privacy" in body
    assert "http://127.0.0.1/exam/invite?token=example" in body
    assert "correctOptionIds" not in body
    assert "lawful" not in body.lower()
    omitted, omitted_body = invitation(
        organization_name="Acme Engineering",
        assessment_title="Screening",
        link="http://127.0.0.1/exam/invite?token=example",
        retention_days=90,
    )
    assert omitted == subject
    assert "90 days" in omitted_body
    assert "Privacy notice:" not in omitted_body


def test_invitation_states_no_retention_period_unless_automatic_deletion_is_active() -> None:
    _subject, body = invitation(
        organization_name="Acme Engineering",
        assessment_title="Screening",
        link="http://127.0.0.1/exam/invite?token=example",
        retention_days=None,
    )
    assert "Retention period" not in body
    assert "days" not in body


def test_report_template_includes_organization_name_and_omits_scores() -> None:
    subject, body = report_published(organization_name="Acme Engineering", assessment_title="Screening")
    assert "Acme Engineering" in subject
    assert "Acme Engineering" in body
    assert "Screening" in body
    assert "correctOptionIds" not in body
    assert "scoreTotal" not in body
