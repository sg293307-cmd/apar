from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils.text import slugify
from simple_history.models import HistoricalRecords


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("An email address is required")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Email-first user. Institution roles live in RoleAssignment, never in the email."""

    username = None
    email = models.EmailField("institutional email", unique=True)
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80)
    display_name = models.CharField(
        max_length=160,
        blank=True,
        help_text="Optional preferred name shown in the portal.",
    )
    last_seen_at = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    objects = UserManager()

    class Meta:
        ordering = ["first_name", "last_name"]

    def __str__(self):
        return self.full_name

    @property
    def full_name(self):
        name = f"{self.first_name} {self.last_name}".strip()
        return self.display_name or name or self.email

    @property
    def initials(self):
        parts = [p for p in self.full_name.replace(".", " ").split() if p]
        if not parts:
            return "NA"
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()

    @property
    def role_assignments(self):
        return self.assignments.filter(is_active=True).select_related("department")

    @property
    def primary_role(self):
        assignments = list(self.role_assignments)
        for role in (
            RoleAssignment.ADMIN,
            RoleAssignment.REPORTING,
            RoleAssignment.REVIEWING,
            RoleAssignment.STAFF,
            RoleAssignment.FEEDBACK,
        ):
            if any(a.role == role for a in assignments):
                return role
        return None

    @property
    def primary_role_label(self):
        if self.is_superuser:
            return "Administrator"
        role = self.primary_role
        return dict(RoleAssignment.ROLE_CHOICES).get(role, "Awaiting role") if role else "Awaiting role"

    def has_role(self, *roles):
        if self.is_superuser and RoleAssignment.ADMIN in roles:
            return True
        return self.role_assignments.filter(role__in=roles).exists()

    @property
    def department(self):
        assignment = self.role_assignments.filter(department__isnull=False).first()
        return assignment.department if assignment else None

    @property
    def is_admin(self):
        return self.is_superuser or self.has_role(RoleAssignment.ADMIN)


class Department(models.Model):
    code = models.CharField(max_length=4, unique=True, help_text="Two-letter initials shown on the left rail.")
    name = models.CharField(max_length=120)
    short_name = models.CharField(max_length=40, blank=True)
    is_active = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=0)
    history = HistoricalRecords()

    class Meta:
        ordering = ["order", "code"]

    def __str__(self):
        return f"{self.code} — {self.name}"

    @property
    def initials(self):
        return self.code.upper()[:2]

    @property
    def slug(self):
        return slugify(self.code)


class RoleAssignment(models.Model):
    ADMIN = "ADMIN"
    REPORTING = "REPORTING"
    REVIEWING = "REVIEWING"
    STAFF = "STAFF"
    FEEDBACK = "FEEDBACK"
    ROLE_CHOICES = [
        (ADMIN, "Admin"),
        (REPORTING, "Reporting Officer"),
        (REVIEWING, "Reviewing Officer"),
        (STAFF, "Staff"),
        (FEEDBACK, "Feedback Giver"),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="assignments")
    role = models.CharField(max_length=16, choices=ROLE_CHOICES)
    department = models.ForeignKey(
        Department,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="role_assignments",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    notes = models.CharField(max_length=240, blank=True)
    history = HistoricalRecords()

    class Meta:
        ordering = ["role", "user__first_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "role", "department"],
                name="uniq_user_role_department",
            )
        ]

    def __str__(self):
        return f"{self.user.full_name} · {self.get_role_display()}"

    @property
    def role_label(self):
        return self.get_role_display()
