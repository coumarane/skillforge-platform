"""Request bounds for organization settings, without a database."""

import pytest
from pydantic import ValidationError

from skillforge.schemas import PatchOrganizationRequest


def test_retention_days_must_stay_inside_the_approved_range() -> None:
    PatchOrganizationRequest(version=1, retentionDays=1)
    PatchOrganizationRequest(version=1, retentionDays=3650)
    with pytest.raises(ValidationError):
        PatchOrganizationRequest(version=1, retentionDays=0)
    with pytest.raises(ValidationError):
        PatchOrganizationRequest(version=1, retentionDays=3651)


def test_invitation_ttl_is_null_or_inside_the_hour_range() -> None:
    PatchOrganizationRequest(version=1, invitationTtlHours=None)
    PatchOrganizationRequest(version=1, invitationTtlHours=1)
    PatchOrganizationRequest(version=1, invitationTtlHours=720)
    with pytest.raises(ValidationError):
        PatchOrganizationRequest(version=1, invitationTtlHours=0)
    with pytest.raises(ValidationError):
        PatchOrganizationRequest(version=1, invitationTtlHours=721)


def test_branding_rejects_html_and_a_bad_accent() -> None:
    PatchOrganizationRequest(version=1, branding={"accentColor": "#112233", "candidateFacingName": "Acme"})
    PatchOrganizationRequest(version=1, branding={"accentColor": "", "candidateFacingName": "Acme"})
    with pytest.raises(ValidationError):
        PatchOrganizationRequest(version=1, branding={"accentColor": "red"})
    with pytest.raises(ValidationError):
        PatchOrganizationRequest(version=1, branding={"candidateFacingName": "<b>Acme</b>"})


def test_privacy_fields_accept_empty_values_and_reject_html_or_a_bad_url() -> None:
    PatchOrganizationRequest(version=1, privacyNoticeUrl="", lawfulBasisNote="")
    PatchOrganizationRequest(version=1, privacyNoticeUrl="https://acme.example/privacy", lawfulBasisNote="Hiring screen")
    with pytest.raises(ValidationError):
        PatchOrganizationRequest(version=1, privacyNoticeUrl="javascript:alert(1)")
    with pytest.raises(ValidationError):
        PatchOrganizationRequest(version=1, lawfulBasisNote="<em>consent</em>")
