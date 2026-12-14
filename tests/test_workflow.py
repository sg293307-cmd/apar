"""End-to-end workflow tests: rating, override guard, submit, finalise, visibility."""

from datetime import date, timedelta

import pytest
from django.urls import reverse

from accounts.models import RoleAssignment, User
from staff.models import APAR, Rating
from tasks.models import AttendanceRecord


@pytest.fixture
def rated_apar(db, apar, parameters):
    """An APAR with evidence and a suggested word on the attendance parameter."""
    start = apar.academic_year.start_date
    for index in range(20):
        AttendanceRecord.objects.create(
            staff=apar.staff,
            date=start + timedelta(days=index),
            status=AttendanceRecord.PRESENT,
        )
    return apar


@pytest.mark.django_db
def test_officer_must_give_reason_when_overriding(client, rated_apar, parameters, officer):
    punctuality = parameters[1]
    client.force_login(officer)
    url = reverse(
        "rating_save", kwargs={"apar_id": rated_apar.pk, "param_code": punctuality.code}
    )

    response = client.post(url, {"final_band": "POOR", "comment": ""}, HTTP_HX_REQUEST="true")

    assert response.status_code == 200
    rating = Rating.objects.get(apar=rated_apar, parameter=punctuality)
    assert rating.final_band == ""
    assert "mandatory" in response.content.decode().lower()


@pytest.mark.django_db
def test_override_with_reason_is_saved_and_audited(client, rated_apar, parameters, officer):
    punctuality = parameters[1]
    client.force_login(officer)
    url = reverse(
        "rating_save", kwargs={"apar_id": rated_apar.pk, "param_code": punctuality.code}
    )

    client.post(url, {"final_band": "POOR", "comment": "Documented poor punctuality."})

    rating = Rating.objects.get(apar=rated_apar, parameter=punctuality)
    assert rating.final_band == "POOR"
    assert rating.is_overridden is True
    assert rating.override_logs.count() == 1
    assert rating.override_logs.first().reason == "Documented poor punctuality."


@pytest.mark.django_db
def test_submit_locks_part_a_for_reporting_officer(client, rated_apar, parameters, officer):
    for parameter in parameters:
        Rating.objects.create(
            apar=rated_apar, parameter=parameter, final_band="GOOD", comment="Done."
        )
    client.force_login(officer)
    url = reverse("apar_submit", kwargs={"apar_id": rated_apar.pk})

    response = client.post(url)

    assert response.status_code == 302
    rated_apar.refresh_from_db()
    assert rated_apar.status == APAR.REVIEWING
    assert rated_apar.submitted_at is not None
    assert rated_apar.overall_score is not None
    assert rated_apar.can_edit_part_a(officer) is False


@pytest.mark.django_db
def test_submit_requires_all_active_parameters(client, rated_apar, parameters, officer):
    client.force_login(officer)
    response = client.post(reverse("apar_submit", kwargs={"apar_id": rated_apar.pk}))

    assert response.status_code == 302
    rated_apar.refresh_from_db()
    assert rated_apar.status == APAR.DRAFT


@pytest.mark.django_db
def test_reviewing_officer_finalises_and_locks(client, rated_apar, parameters, reviewer):
    for parameter in parameters:
        Rating.objects.create(
            apar=rated_apar, parameter=parameter, final_band="GOOD", comment="Done."
        )
    rated_apar.status = APAR.REVIEWING
    rated_apar.recalculate_overall()
    rated_apar.save()
    client.force_login(reviewer)

    response = client.post(
        reverse("review_apar", kwargs={"pk": rated_apar.pk}),
        {
            "part_b_assessment": "GOOD",
            "communicable_remarks": "Steady, reliable work throughout the year.",
            "development_suggestions": "Advanced networking certification.",
            "action": "finalize",
        },
    )

    assert response.status_code == 302
    rated_apar.refresh_from_db()
    assert rated_apar.status == APAR.FINALIZED
    assert rated_apar.is_locked is True
    assert rated_apar.finalized_at is not None
    assert rated_apar.communicable_remarks.startswith("Steady")


@pytest.mark.django_db
def test_staff_cannot_open_rating_workspace(client, apar, staff_user):
    client.force_login(staff_user)
    response = client.get(reverse("rating_workspace", kwargs={"apar_id": apar.pk}))
    assert response.status_code == 403


@pytest.mark.django_db
def test_staff_sees_communicated_remarks_only_after_finalisation(client, apar, staff_user):
    client.force_login(staff_user)

    in_process = client.get(reverse("staff_remarks", kwargs={"pk": apar.pk}))
    assert in_process.status_code == 200
    assert b"still in process" in in_process.content

    apar.status = APAR.FINALIZED
    apar.communicable_remarks = "Well done."
    apar.save()
    final = client.get(reverse("staff_remarks", kwargs={"pk": apar.pk}))
    assert final.status_code == 200
    assert b"Well done" in final.content


@pytest.mark.django_db
def test_other_staff_cannot_read_someone_elses_remarks(client, apar, department):
    intruder = User.objects.create_user(
        email="intruder@nitp.ac.in", password="x", first_name="Other", last_name="Person"
    )
    RoleAssignment.objects.create(user=intruder, role=RoleAssignment.STAFF, department=department)
    apar.status = APAR.FINALIZED
    apar.communicable_remarks = "Private."
    apar.save()
    client.force_login(intruder)

    response = client.get(reverse("staff_remarks", kwargs={"pk": apar.pk}))
    assert response.status_code == 403


@pytest.mark.django_db
def test_public_feedback_token_is_single_use(client, apar):
    from feedback.models import FeedbackCampaign, FeedbackToken

    campaign = FeedbackCampaign.objects.create(
        staff=apar.staff,
        academic_year=apar.academic_year,
        title="Mid-year feedback",
        audience=FeedbackCampaign.STUDENT,
        opens_at=date(2026, 4, 1),
        closes_at=date(2027, 3, 31),
    )
    token = FeedbackToken.objects.create(campaign=campaign)

    payload = {"knowledge": 5, "helpfulness": 4, "communication": 5, "reliability": 4, "comment": "Helpful."}
    response = client.post(reverse("feedback_public_submit", args=[token.token]), payload)
    assert response.status_code == 302

    token.refresh_from_db()
    assert token.used_at is not None
    assert token.campaign.responses.count() == 1

    again = client.post(
        reverse("feedback_public_submit", args=[token.token]),
        payload,
    )
    assert again.status_code == 410
    assert token.campaign.responses.count() == 1
