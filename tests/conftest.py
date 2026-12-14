"""Shared pytest fixtures for the APAR Portal test suite."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from accounts.models import Department, RoleAssignment, User
from staff.models import APAR, AcademicYear, Parameter, StaffProfile


@pytest.fixture
def department(db):
    return Department.objects.create(code="CS", name="Computer Science & Engineering", order=1)


@pytest.fixture
def year(db):
    today = timezone.localdate()
    return AcademicYear.objects.create(
        name="Test-2026",
        start_date=date(2026, 4, 1),
        end_date=date(2027, 3, 31),
        review_deadline=date(2027, 3, 31),
        is_active=True,
    )


@pytest.fixture
def officer(db, department):
    user = User.objects.create_user(
        email="officer@nitp.ac.in", password="x", first_name="Ananya", last_name="Verma"
    )
    RoleAssignment.objects.create(user=user, role=RoleAssignment.REPORTING, department=department)
    return user


@pytest.fixture
def reviewer(db, department):
    user = User.objects.create_user(
        email="reviewer@nitp.ac.in", password="x", first_name="Ramesh", last_name="Prasad"
    )
    RoleAssignment.objects.create(user=user, role=RoleAssignment.REVIEWING, department=department)
    return user


@pytest.fixture
def staff_user(db, department):
    return User.objects.create_user(
        email="ravi@nitp.ac.in", password="x", first_name="Ravi", last_name="Kumar"
    )


@pytest.fixture
def staff_profile(db, department, staff_user, officer, reviewer):
    profile = StaffProfile.objects.create(
        user=staff_user,
        employee_code="NITP-CS-001",
        department=department,
        lab_name="AI Lab",
        father_name="Suresh Kumar",
        date_of_birth=date(1990, 1, 15),
        designation="Technical Assistant",
        pay_level="Level 6",
        date_of_joining=date(2018, 7, 2),
        current_post_since=date(2021, 7, 1),
        reporting_officer=officer,
        reviewing_officer=reviewer,
    )
    RoleAssignment.objects.create(
        user=staff_user, role=RoleAssignment.STAFF, department=department
    )
    return profile


@pytest.fixture
def apar(db, year, staff_profile):
    return APAR.objects.create(
        staff=staff_profile,
        academic_year=year,
        status=APAR.DRAFT,
        reporting_officer=staff_profile.reporting_officer,
        reviewing_officer=staff_profile.reviewing_officer,
    )


@pytest.fixture
def parameters(db):
    return [
        Parameter.objects.create(
            code="technical_knowledge",
            name="Technical Knowledge",
            short_name="Technical knowledge",
            category=Parameter.TECHNICAL,
            weight=Decimal("1.50"),
            order=1,
            evidence_sources=["quiz", "tasks"],
        ),
        Parameter.objects.create(
            code="punctuality",
            name="Punctuality and regularity",
            short_name="Punctuality",
            category=Parameter.CONDUCT,
            weight=Decimal("1.00"),
            order=2,
            evidence_sources=["attendance"],
        ),
    ]
