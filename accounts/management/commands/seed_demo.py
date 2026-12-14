"""Idempotent demo dataset for evaluation and screenshots.

Usage:  python manage.py seed_demo
The command is safe to re-run: it updates the same demo rows and never touches
non-demo accounts.
"""

import random
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import Department, RoleAssignment, User
from feedback.models import FeedbackCampaign, FeedbackResponse, FeedbackToken
from quiz.models import Question, Quiz, QuizAttempt
from scoring.constants import Band
from scoring.models import ScoringSettings
from scoring.services import refresh_suggestion, suggest_rating
from staff.models import APAR, AcademicYear, Parameter, Rating, StaffProfile
from tasks.models import AttendanceRecord, FaultTicket, Task

DEMO_PASSWORD = "AparDemo!2026"
random.seed(20261212)

DEPARTMENTS = [
    ("CS", "Computer Science & Engineering", "CSE"),
    ("EC", "Electronics & Communication Engineering", "ECE"),
    ("ME", "Mechanical Engineering", "ME"),
    ("CE", "Civil Engineering", "CE"),
    ("EE", "Electrical Engineering", "EE"),
    ("PH", "Physics", "Physics"),
]

PARAMETERS = [
    ("technical_knowledge", "Technical Knowledge", "Technical Knowledge", "TECHNICAL", "1.20", 1,
     ["quiz", "tasks"]),
    ("administrative_procedure", "Knowledge of Administrative Procedure", "Administrative Procedure", "ADMIN", "1.00", 2,
     ["admin_quiz", "tasks"]),
    ("quality_of_work", "Quality of Work", "Quality of Work", "TECHNICAL", "1.20", 3, ["tasks", "tickets"]),
    ("output_of_work", "Output of Work", "Output of Work", "TECHNICAL", "1.20", 4, ["tasks"]),
    ("punctuality", "Punctuality", "Punctuality", "CONDUCT", "1.00", 5, ["attendance"]),
    ("reliability", "Reliability", "Reliability", "CONDUCT", "1.00", 6, ["tickets", "attendance"]),
    ("initiative", "Initiative", "Initiative", "CONDUCT", "1.00", 7, ["tasks", "tickets"]),
    ("receptivity", "Receptivity of Ideas", "Receptivity", "CONDUCT", "0.90", 8, ["feedback"]),
    ("relationships", "Relationship with Fellow Workers / Students / Supervisors", "Relationships", "CONDUCT", "0.90", 9,
     ["feedback"]),
    ("remedy_defects", "Steps Taken to Remedy Defects", "Remedy of Defects", "TECHNICAL", "1.00", 10, ["tickets"]),
    ("safety", "Safety Consciousness", "Safety", "TECHNICAL", "0.80", 11, ["tickets", "attendance"]),
    ("record_keeping", "Record Keeping & Compliance", "Record Keeping", "ADMIN", "0.80", 12,
     ["tasks", "admin_quiz"]),
]

PEOPLE = [
    {
        "email": "admin@nitp.ac.in", "first": "Portal", "last": "Administrator", "role": "ADMIN",
        "dept": "CS", "staff": False,
    },
    {
        "email": "registrar@nitp.ac.in", "first": "Meera", "last": "Sharan", "role": "ADMIN",
        "dept": "CS", "staff": False,
    },
    {
        "email": "oic.cs@nitp.ac.in", "first": "Ananya", "last": "Verma", "role": "REPORTING",
        "dept": "CS", "staff": False, "title": "Dr.",
    },
    {
        "email": "oic.ec@nitp.ac.in", "first": "Sanjay", "last": "Ranjan", "role": "REPORTING",
        "dept": "EC", "staff": False, "title": "Dr.",
    },
    {
        "email": "review@nitp.ac.in", "first": "Ramesh", "last": "Prasad", "role": "REVIEWING",
        "dept": "CS", "staff": False, "title": "Prof.",
    },
    {
        "email": "r.kumar@nitp.ac.in", "first": "Ravi", "last": "Kumar", "role": "STAFF", "dept": "CS",
        "title": "Mr.", "staff": True,
        "profile": dict(
            employee_code="NITP-TS-014", lab_name="AI & Data Science Lab",
            father_name="Mohan Kumar", date_of_birth=date(1986, 3, 14),
            designation="Senior Technician", employment_type="PERMANENT",
            pay_level="Level 6 (₹35,400 – ₹1,12,400)", date_of_joining=date(2012, 8, 1),
            current_post_since=date(2019, 7, 1), highest_qualification="Diploma in Computer Engineering",
            office_phone="0612-237-1234", office_location="CSE Block, Room 214",
            reporting="oic.cs@nitp.ac.in", reviewing="review@nitp.ac.in",
        ),
    },
    {
        "email": "s.nair@nitp.ac.in", "first": "Sneha", "last": "Nair", "role": "STAFF", "dept": "EC",
        "title": "Ms.", "staff": True,
        "profile": dict(
            employee_code="NITP-TS-027", lab_name="VLSI Design Lab",
            father_name="K. R. Nair", date_of_birth=date(1992, 11, 2),
            designation="Lab Assistant", employment_type="CONTRACT",
            pay_level="Level 4 (₹25,500 – ₹81,100)", date_of_joining=date(2017, 1, 16),
            current_post_since=date(2017, 1, 16), highest_qualification="B.Sc. Electronics",
            office_phone="0612-237-1260", office_location="EC Block, Room 108",
            reporting="oic.ec@nitp.ac.in", reviewing="review@nitp.ac.in",
        ),
    },
    {
        "email": "a.patel@nitp.ac.in", "first": "Amit", "last": "Patel", "role": "STAFF", "dept": "ME",
        "title": "Mr.", "staff": True,
        "profile": dict(
            employee_code="NITP-TS-031", lab_name="Central Workshop",
            father_name="Ramesh Patel", date_of_birth=date(1989, 6, 8),
            designation="Junior Technician", employment_type="PERMANENT",
            pay_level="Level 3 (₹21,700 – ₹69,100)", date_of_joining=date(2014, 9, 10),
            current_post_since=date(2014, 9, 10), highest_qualification="ITI Machinist",
            office_phone="0612-237-1290", office_location="Workshop, Bay 3",
            reporting="oic.cs@nitp.ac.in", reviewing="review@nitp.ac.in",
        ),
    },
    {
        "email": "p.devi@nitp.ac.in", "first": "Priya", "last": "Devi", "role": "STAFF", "dept": "CE",
        "title": "Ms.", "staff": True,
        "profile": dict(
            employee_code="NITP-TS-022", lab_name="Environmental Engineering Lab",
            father_name="Suresh Devi", date_of_birth=date(1984, 2, 20),
            designation="Technician", employment_type="PERMANENT",
            pay_level="Level 5 (₹29,200 – ₹92,300)", date_of_joining=date(2009, 7, 20),
            current_post_since=date(2016, 4, 1), highest_qualification="Diploma in Civil Engineering",
            office_phone="0612-237-1288", office_location="Civil Block, Room 12",
            reporting="oic.cs@nitp.ac.in", reviewing="review@nitp.ac.in",
        ),
    },
    {
        "email": "v.singh@nitp.ac.in", "first": "Vikram", "last": "Singh", "role": "STAFF", "dept": "EE",
        "title": "Mr.", "staff": True,
        "profile": dict(
            employee_code="NITP-TS-039", lab_name="Power Electronics Lab",
            father_name="Balbir Singh", date_of_birth=date(1994, 9, 30),
            designation="Lab Assistant", employment_type="CONTRACT",
            pay_level="Level 4 (₹25,500 – ₹81,100)", date_of_joining=date(2021, 2, 1),
            current_post_since=date(2021, 2, 1), highest_qualification="B.Tech Electrical",
            office_phone="0612-237-1244", office_location="EE Block, Room 6",
            reporting="oic.ec@nitp.ac.in", reviewing="review@nitp.ac.in",
        ),
    },
    {
        "email": "m.hussain@nitp.ac.in", "first": "Md.", "last": "Hussain", "role": "STAFF", "dept": "PH",
        "title": "Mr.", "staff": True,
        "profile": dict(
            employee_code="NITP-TS-017", lab_name="Materials Science Lab",
            father_name="A. Hussain", date_of_birth=date(1982, 1, 11),
            designation="Senior Technician", employment_type="PERMANENT",
            pay_level="Level 6 (₹35,400 – ₹1,12,400)", date_of_joining=date(2007, 11, 5),
            current_post_since=date(2015, 6, 1), highest_qualification="B.Sc. Physics",
            office_phone="0612-237-1301", office_location="Physics Block, Room 9",
            reporting="oic.cs@nitp.ac.in", reviewing="review@nitp.ac.in",
        ),
    },
    {
        "email": "n.jha@nitp.ac.in", "first": "Neha", "last": "Jha", "role": "STAFF", "dept": "CS",
        "title": "Ms.", "staff": True,
        "profile": dict(
            employee_code="NITP-TS-044", lab_name="Networking Lab",
            father_name="Binod Jha", date_of_birth=date(1995, 5, 19),
            designation="Junior Technician", employment_type="CONTRACT",
            pay_level="Level 3 (₹21,700 – ₹69,100)", date_of_joining=date(2020, 12, 1),
            current_post_since=date(2020, 12, 1), highest_qualification="B.Sc. IT",
            office_phone="0612-237-1238", office_location="CSE Block, Room 117",
            reporting="oic.cs@nitp.ac.in", reviewing="review@nitp.ac.in",
        ),
    },
    {
        "email": "s.gupta@nitp.ac.in", "first": "Saurabh", "last": "Gupta", "role": "STAFF", "dept": "CS",
        "title": "Mr.", "staff": True,
        "profile": dict(
            employee_code="NITP-TS-048", lab_name="Hardware Lab",
            father_name="Vinod Gupta", date_of_birth=date(1996, 8, 7),
            designation="Junior Technician", employment_type="PERMANENT",
            pay_level="Level 3 (₹21,700 – ₹69,100)", date_of_joining=date(2022, 8, 16),
            current_post_since=date(2022, 8, 16), highest_qualification="Diploma in Electronics",
            office_phone="0612-237-1241", office_location="CSE Block, Room 28",
            reporting="oic.cs@nitp.ac.in", reviewing="review@nitp.ac.in",
        ),
    },
    {
        "email": "feedback.giver@nitp.ac.in", "first": "Student", "last": "Representative", "role": "FEEDBACK",
        "dept": "CS", "staff": False,
    },
]

APAR_STATE = {
    "r.kumar@nitp.ac.in": ("DRAFT", 4, 0),
    "s.nair@nitp.ac.in": ("REPORTING", 9, 1),
    "a.patel@nitp.ac.in": ("REVIEWING", 12, 2),
    "p.devi@nitp.ac.in": ("FINALIZED", 12, 1),
    "v.singh@nitp.ac.in": ("DRAFT", 0, 0),
    "m.hussain@nitp.ac.in": ("REPORTING", 12, 2),
    "n.jha@nitp.ac.in": ("FINALIZED", 12, 1),
    "s.gupta@nitp.ac.in": ("DRAFT", 2, 0),
}

QUIZ_DATA = [
    {
        "title": "Laboratory Safety & Equipment Handling",
        "category": "TECHNICAL",
        "description": "Core technical quiz for technical staff. Auto-graded; best attempt feeds Technical Knowledge.",
        "questions": [
            ("What should you do first when a piece of lab equipment emits smoke?",
             ["Switch off power at the isolation point", "Open the equipment cover", "Continue and observe",
              "Spray water"], 0),
            ("Which PPE is mandatory while handling concentrated acids?",
             ["Cotton gloves only", "Goggles, acid-resistant gloves and apron", "A lab coat only",
              "No PPE if working quickly"], 1),
            ("A 5 kΩ resistor with 10 mA current has a voltage drop of:",
             ["0.5 V", "5 V", "50 V", "500 V"], 2),
            ("The first step in troubleshooting a network outage is:",
             ["Replace the switch", "Check physical link and LEDs", "Reinstall all drivers", "Escalate to vendor"], 1),
            ("Which log must be updated after resolving a recurring equipment fault?",
             ["Attendance register", "Fault ticket and maintenance log", "Purchase register", "Leave register"], 1),
            ("A calibrated instrument's calibration due date has passed. You should:",
             ["Use it for non-critical work", "Send it for calibration and tag it out of service",
              "Recalibrate it yourself", "Ignore if readings look normal"], 1),
        ],
    },
    {
        "title": "NIT Patna Administrative Procedures",
        "category": "ADMIN",
        "description": "Purchasing, records and compliance for administrative procedure ratings.",
        "questions": [
            ("A quotation-based purchase below ₹25,000 generally requires:",
             ["Open tender", "Three quotations and comparative statement", "No documentation", "E-procurement only"], 1),
            ("Which document is essential before a lab consumable is purchased?",
             ["Approved indent and budget availability", "A student letter", "A vendor catalogue", "A circular only"], 0),
            ("Old equipment that is beyond repair is disposed of through:",
             ["The lab assistant's decision", "Condemnation committee process", "Direct sale", "Transfer to a student"], 1),
            ("An APAR is normally finalised within which period after the year ends?",
             ["One month", "Three months", "Six months", "Two years"], 1),
            ("Personal data should be retained only:",
             ["Forever for convenience", "As long as needed for the stated purpose and legal retention",
              "Until the next student batch", "In shared spreadsheets"], 1),
        ],
    },
]


class Command(BaseCommand):
    help = "Create an idempotent, realistic demo dataset for the APAR Portal."

    @transaction.atomic
    def handle(self, *args, **options):
        today = timezone.localdate()
        year_start = date(today.year if today.month >= 7 else today.year - 1, 7, 1)
        year_end = date(year_start.year + 1, 6, 30)
        review_deadline = date(year_start.year + 1, 3, 31)
        year_name = f"{year_start.year}-{str(year_start.year + 1)[-2:]}"

        departments = {}
        for order, (code, name, short) in enumerate(DEPARTMENTS):
            dept, _ = Department.objects.update_or_create(
                code=code, defaults={"name": name, "short_name": short, "order": order, "is_active": True}
            )
            departments[code] = dept

        current_year, _ = AcademicYear.objects.update_or_create(
            name=year_name,
            defaults={
                "start_date": year_start,
                "end_date": year_end,
                "review_deadline": review_deadline,
                "is_active": True,
            },
        )
        AcademicYear.objects.update_or_create(
            name=f"{year_start.year - 1}-{str(year_start.year)[-2:]}",
            defaults={
                "start_date": year_start.replace(year=year_start.year - 1),
                "end_date": year_end.replace(year=year_end.year - 1),
                "review_deadline": review_deadline.replace(year=review_deadline.year - 1),
                "is_active": False,
            },
        )

        for code, name, short, category, weight, order, sources in PARAMETERS:
            Parameter.objects.update_or_create(
                code=code,
                defaults={
                    "name": name,
                    "short_name": short,
                    "category": category,
                    "weight": Decimal(weight),
                    "order": order,
                    "evidence_sources": sources,
                    "is_active": True,
                    "description": f"Assessment of {name.lower()} supported by {', '.join(sources)} evidence.",
                },
            )

        scoring = ScoringSettings.load()
        scoring.updated_by = None
        scoring.save()

        users = {}
        for person in PEOPLE:
            email = person["email"]
            user, created = User.objects.update_or_create(
                email=email,
                defaults={
                    "first_name": person["first"],
                    "last_name": person["last"],
                    "is_active": True,
                    "is_staff": person["role"] == "ADMIN",
                    "is_superuser": person["email"] == "admin@nitp.ac.in",
                },
            )
            if created or not user.has_usable_password():
                user.set_password(DEMO_PASSWORD)
                user.save()
            users[email] = user
            RoleAssignment.objects.update_or_create(
                user=user,
                role=person["role"],
                department=departments[person["dept"]],
                defaults={"is_active": True, "notes": "Seeded demo role"},
            )

        profiles = {}
        for person in PEOPLE:
            if not person.get("staff"):
                continue
            data = person["profile"]
            user = users[person["email"]]
            profile, _ = StaffProfile.objects.update_or_create(
                user=user,
                defaults={
                    "employee_code": data["employee_code"],
                    "department": departments[person["dept"]],
                    "lab_name": data["lab_name"],
                    "father_name": data["father_name"],
                    "date_of_birth": data["date_of_birth"],
                    "designation": data["designation"],
                    "employment_type": data["employment_type"],
                    "pay_level": data["pay_level"],
                    "date_of_joining": data["date_of_joining"],
                    "current_post_since": data["current_post_since"],
                    "highest_qualification": data["highest_qualification"],
                    "office_phone": data["office_phone"],
                    "office_location": data["office_location"],
                    "reporting_officer": users[data["reporting"]],
                    "reviewing_officer": users[data["reviewing"]],
                    "is_active": True,
                },
            )
            profiles[person["email"]] = profile

        quizzes = {}
        for quiz_data in QUIZ_DATA:
            quiz, _ = Quiz.objects.update_or_create(
                title=quiz_data["title"],
                defaults={
                    "category": quiz_data["category"],
                    "description": quiz_data["description"],
                    "is_active": True,
                    "pass_percentage": 60,
                },
            )
            for order, (text, options, correct_index) in enumerate(quiz_data["questions"]):
                Question.objects.update_or_create(
                    quiz=quiz,
                    text=text,
                    defaults={
                        "options": options,
                        "correct_index": correct_index,
                        "marks": 1,
                        "order": order,
                        "explanation": "Refer to the NIT Patna lab manual and institute procedures.",
                    },
                )
            quizzes[quiz.category] = quiz

        # Evidence per staff member ------------------------------------------------
        staff_quality = {
            "r.kumar@nitp.ac.in": 0.94,
            "s.nair@nitp.ac.in": 0.86,
            "a.patel@nitp.ac.in": 0.79,
            "p.devi@nitp.ac.in": 0.91,
            "v.singh@nitp.ac.in": 0.72,
            "m.hussain@nitp.ac.in": 0.88,
            "n.jha@nitp.ac.in": 0.83,
            "s.gupta@nitp.ac.in": 0.76,
        }
        for email, profile in profiles.items():
            quality = staff_quality[email]
            self._seed_attendance(profile, year_start, today, quality)
            self._seed_tasks(profile, users, year_start, today, quality, email)
            self._seed_tickets(profile, year_start, today, quality)
            self._seed_quizzes(profile, quizzes, quality, year_start)
            self._seed_feedback(profile, current_year, users["oic.cs@nitp.ac.in"], quality, today, review_deadline)

        # APARs, suggestions and final ratings ------------------------------------
        for email, profile in profiles.items():
            status, rated_count, override_count = APAR_STATE[email]
            apar, _ = APAR.objects.update_or_create(
                staff=profile,
                academic_year=current_year,
                defaults={
                    "reporting_officer": profile.reporting_officer,
                    "reviewing_officer": profile.reviewing_officer,
                    "created_by": users["admin@nitp.ac.in"],
                },
            )
            self._seed_ratings(apar, status, rated_count, override_count, users, today)
            self._seed_part_b(apar, status, profile, users, today)

        self.stdout.write(self.style.SUCCESS("\nAPAR Portal demo data ready."))
        self.stdout.write(f"  Academic year: {current_year.name} (deadline {review_deadline:%d %b %Y})")
        self.stdout.write(f"  Staff: {len(profiles)} · Parameters: {Parameter.objects.filter(is_active=True).count()}")
        self.stdout.write("\n  Demo sign-in (password for all accounts: %s)" % DEMO_PASSWORD)
        self.stdout.write("  Admin:              admin@nitp.ac.in")
        self.stdout.write("  Reporting Officer:  oic.cs@nitp.ac.in")
        self.stdout.write("  Reviewing Officer:  review@nitp.ac.in")
        self.stdout.write("  Staff:              r.kumar@nitp.ac.in")
        self.stdout.write("  Use the one-click demo buttons on the sign-in page.\n")

    # ------------------------------------------------------------------
    def _seed_attendance(self, profile, start, today, quality):
        end = min(today, date(start.year + 1, 6, 30))
        day = start
        index = 0
        while day <= end:
            if day.weekday() < 5:
                roll = random.random()
                status = AttendanceRecord.PRESENT
                minutes = 0
                if roll > quality + 0.035:
                    status = AttendanceRecord.ABSENT
                elif roll > quality - 0.03:
                    status = AttendanceRecord.LATE
                    minutes = random.choice([6, 8, 11, 14, 18, 24])
                elif index % 57 == 0:
                    status = AttendanceRecord.LEAVE
                AttendanceRecord.objects.update_or_create(
                    staff=profile,
                    date=day,
                    defaults={
                        "status": status,
                        "minutes_late": minutes,
                        "remarks": "Seeded from biometric register" if status != AttendanceRecord.PRESENT else "",
                        "source": "seed-csv",
                    },
                )
                index += 1
            day += timedelta(days=1)

    def _seed_tasks(self, profile, users, start, today, quality, email):
        titles = [
            "Calibrate lab oscilloscopes (Q3)",
            "Prepare B.Tech lab batch schedules",
            "Repair network switch in lab 204",
            "Update equipment inventory register",
            "Conduct safety induction for new interns",
            "Install Python and CUDA on GPU workstation",
            "Maintain stock register for consumables",
            "Assist M.Tech project setup",
            "Prepare demonstration kit for open day",
            "Servicing of fume hood exhaust",
            "Digitise old purchase records",
            "Support end-semester practical examinations",
            "Replace faulty power supply units",
            "Update software licences inventory",
        ]
        count = 12 if email in {"r.kumar@nitp.ac.in", "m.hussain@nitp.ac.in"} else 9
        for index, title in enumerate(titles[:count]):
            assigned = start + timedelta(days=7 + index * 11)
            if assigned > today:
                assigned = today - timedelta(days=3)
            due = assigned + timedelta(days=random.choice([7, 10, 14, 18]))
            complete = random.random() < quality
            status = Task.COMPLETED if complete else (Task.IN_PROGRESS if index % 3 == 0 else Task.ASSIGNED)
            completed_on = None
            if complete:
                lag = random.choice([-2, -1, 0, 0, 1, 2, 4])
                completed_on = min(today, due + timedelta(days=lag))
                if completed_on < assigned:
                    completed_on = assigned + timedelta(days=1)
            task, _ = Task.objects.update_or_create(
                staff=profile,
                title=title,
                assigned_on=assigned,
                defaults={
                    "description": f"Scheduled lab activity recorded in the {profile.lab_name} work log.",
                    "category": random.choice(["Lab operations", "Maintenance", "Records", "Teaching support"]),
                    "priority": random.choice(["NORMAL", "NORMAL", "HIGH", "LOW"]),
                    "assigned_by": users["oic.cs@nitp.ac.in"] if email in {"r.kumar@nitp.ac.in", "s.gupta@nitp.ac.in", "n.jha@nitp.ac.in"} else users["oic.ec@nitp.ac.in"],
                    "due_on": due,
                    "completed_on": completed_on,
                    "status": status,
                    "review_note": "On time" if complete and completed_on and completed_on <= due else "",
                },
            )

    def _seed_tickets(self, profile, start, today, quality):
        titles = [
            ("UPS battery failure in server rack", "Electrical", "HIGH"),
            ("Projector HDMI port not working", "Equipment", "NORMAL"),
            ("Air-conditioner water leakage", "Facilities", "HIGH"),
            ("Lab printer paper jam", "Equipment", "LOW"),
            ("LAN port dead in row 4", "Network", "NORMAL"),
            ("Oscilloscope channel 2 drift", "Calibration", "NORMAL"),
            ("Fume hood blower noise", "Facilities", "HIGH"),
            ("Access control card reader offline", "Security", "URGENT"),
            ("Workstation GPU not detected", "Equipment", "HIGH"),
            ("Water purifier filter replacement", "Facilities", "LOW"),
            ("Soldering station temperature unstable", "Equipment", "NORMAL"),
            ("Lab door lock jammed", "Facilities", "NORMAL"),
        ]
        for index, (title, category, priority) in enumerate(titles[:10]):
            opened_day = max(start, today - timedelta(days=20 + index * 9))
            opened_at = timezone.make_aware(datetime.combine(opened_day, time(hour=9 + index % 7)))
            resolved = random.random() < quality + 0.02
            resolved_at = None
            status = FaultTicket.OPEN if index % 5 == 4 else FaultTicket.IN_PROGRESS
            if resolved:
                status = FaultTicket.RESOLVED
                resolved_at = opened_at + timedelta(hours=random.choice([3, 6, 11, 18, 24, 31, 46, 55, 72]))
                if resolved_at > timezone.now():
                    resolved_at = timezone.now() - timedelta(hours=2)
            ticket, _ = FaultTicket.objects.update_or_create(
                staff=profile,
                title=title,
                defaults={
                    "description": f"Reported through the lab fault register for {profile.lab_name}.",
                    "category": category,
                    "reported_by": random.choice(["Student lab representative", "Faculty member", "Security desk"]),
                    "priority": priority,
                    "status": status,
                    "opened_at": opened_at,
                    "resolved_at": resolved_at,
                    "resolution_notes": "Component replaced and tested." if resolved else "",
                },
            )

    def _seed_quizzes(self, profile, quizzes, quality, start):
        for category, quiz in quizzes.items():
            for attempt_no in range(2):
                value = min(0.98, max(0.45, quality - 0.08 + random.random() * 0.14))
                correct = int(round(value * quiz.max_score))
                percentage = (
                    Decimal(str(round(correct / quiz.max_score * 100, 2))) if quiz.max_score else Decimal("0")
                )
                submitted = timezone.make_aware(
                    datetime.combine(start + timedelta(days=40 + attempt_no * 60), time(11, 30))
                )
                if submitted > timezone.now():
                    submitted = timezone.now() - timedelta(days=5)
                QuizAttempt.objects.update_or_create(
                    staff=profile,
                    quiz=quiz,
                    submitted_at=submitted,
                    defaults={
                        "answers": {},
                        "score": correct,
                        "max_score": quiz.max_score,
                        "percentage": percentage,
                        "passed": percentage >= quiz.pass_percentage,
                        "started_at": submitted - timedelta(minutes=18),
                    },
                )

    def _seed_feedback(self, profile, year, creator, quality, today, deadline):
        for audience in ["STUDENT", "COLLEAGUE"]:
            title = f"{audience.title()} feedback · {profile.lab_name}"
            campaign, _ = FeedbackCampaign.objects.update_or_create(
                staff=profile,
                academic_year=year,
                title=title,
                defaults={
                    "audience": audience,
                    "opens_at": max(year.start_date, today - timedelta(days=120)),
                    "closes_at": deadline,
                    "is_active": True,
                    "created_by": creator,
                },
            )
            target_tokens = 16 if profile.user.email == "r.kumar@nitp.ac.in" else 10
            if campaign.tokens.count() < target_tokens:
                FeedbackToken.objects.bulk_create(
                    [FeedbackToken(campaign=campaign) for _ in range(target_tokens - campaign.tokens.count())]
                )
            target_responses = (9 if profile.user.email == "r.kumar@nitp.ac.in" else 5) if audience == "STUDENT" else 4
            while campaign.responses.count() < target_responses:
                base = max(2, min(5, round(quality * 5 + random.choice([-1, 0, 0, 1]))))
                scores = {}
                for key in ["knowledge", "helpfulness", "communication", "reliability"]:
                    scores[key] = max(1, min(5, base + random.choice([-1, 0, 0, 1])))
                average = sum(scores.values()) / 4
                FeedbackResponse.objects.create(
                    campaign=campaign,
                    scores=scores,
                    comment=random.choice(
                        [
                            "Very helpful during the lab; explained the equipment patiently.",
                            "Quick to respond when the workstation failed.",
                            "Keeps the lab organised and safe.",
                            "",
                            "Would appreciate a little more notice before schedule changes.",
                        ]
                    ),
                    overall_score=Decimal(str(round(average / 5 * 100, 2))),
                )
            used = min(campaign.responses.count(), campaign.tokens.count())
            for token in campaign.tokens.all()[:used]:
                if not token.used_at:
                    token.used_at = timezone.now() - timedelta(days=random.randint(1, 40))
                    token.save(update_fields=["used_at"])

    def _seed_ratings(self, apar, status, rated_count, override_count, users, today):
        parameters = list(Parameter.objects.filter(is_active=True).order_by("order"))
        # Start from a clean slate for the demo APAR's ratings.
        apar.ratings.all().delete()
        for index, parameter in enumerate(parameters):
            rating, evidence = refresh_suggestion(apar, parameter)
            if index < rated_count:
                score = evidence["score"] or 65
                # A handful of deliberate overrides demonstrate the audit flow.
                override = index < override_count
                if override:
                    if score >= 84:
                        final = Band.OUTSTANDING
                    elif score >= 68:
                        final = Band.VERY_GOOD
                    else:
                        final = Band.GOOD
                else:
                    final = evidence["band"] or Band.GOOD
                rating.final_band = final
                rating.officer = apar.reporting_officer
                rating.comment = (
                    "Officer override: observed performance and direct supervision support a higher band than "
                    "the numeric evidence alone. Reason recorded for audit."
                    if final != (evidence["band"] or Band.GOOD)
                    else ""
                )
                rating.evidence_snapshot = rating.evidence_snapshot or {}
                rating.save()
                if rating.is_overridden:
                    rating.record_override(apar.reporting_officer, rating.comment)
        if status == APAR.DRAFT:
            apar.status = APAR.DRAFT
            apar.submitted_at = None
            apar.finalized_at = None
            apar.reviewed_at = None
        else:
            apar.recalculate_overall()
            apar.final_overall_band = apar.suggested_overall_band
            if status in {APAR.REVIEWING, APAR.FINALIZED}:
                apar.status = APAR.REVIEWING
                apar.submitted_at = timezone.make_aware(
                    datetime.combine(apar.academic_year.start_date + timedelta(days=150), time(15, 0))
                )
            else:
                apar.status = APAR.REPORTING
                apar.submitted_at = None
        apar.save()

    def _seed_part_b(self, apar, status, profile, users, today):
        if status != "FINALIZED":
            apar.part_b_assessment = ""
            apar.communicable_remarks = ""
            apar.development_suggestions = ""
            apar.other_comments = ""
            apar.finalized_at = None
            apar.save()
            return
        apar.part_b_assessment = Band.VERY_GOOD
        apar.length_of_service = profile.service_years
        apar.communicable_remarks = (
            f"{profile.user.full_name} is a dependable member of the {profile.lab_name} team. "
            "Work quality is consistently good, records are maintained carefully, and students "
            "find the lab approachable. Attendance and response times are satisfactory."
        )
        apar.development_suggestions = (
            "Complete the advanced instrumentation calibration module and mentor a junior technician "
            "during the next semester."
        )
        apar.other_comments = "Recommended for consideration for the institute's technical excellence recognition."
        apar.status = APAR.FINALIZED
        apar.reviewed_at = timezone.make_aware(
            datetime.combine(apar.academic_year.start_date + timedelta(days=220), time(12, 0))
        )
        apar.finalized_at = apar.reviewed_at
        apar.final_overall_band = apar.suggested_overall_band or Band.VERY_GOOD
        apar.save()
