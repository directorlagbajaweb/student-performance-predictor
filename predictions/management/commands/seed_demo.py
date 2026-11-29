"""Create (or remove) demo accounts and students.

    python manage.py seed_demo          # create demo data (safe to run again)
    python manage.py seed_demo --clear  # remove only the demo data
"""

import random

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import User
from predictions.models import ActualResult, LecturerProfile, StudentProfile
from predictions.services import make_prediction

DEMO_PASSWORD = "Demo@12345"
DEMO_EMAIL_DOMAIN = "demo.example.com"
STUDENT_PREFIX = "demo_student_"
NAMED_ACCOUNTS = ["admin_demo", "lecturer_demo", "student_demo"]
NUM_STUDENTS = 60
NUM_RESULTS = 15
SESSION = "2025/2026"
SEED = 2026

DEPARTMENTS = {
    "Computer Science": "CSC",
    "Mathematics": "MTH",
    "Physics": "PHY",
}
ENTRY_YEAR = {100: 2025, 200: 2024, 300: 2023, 400: 2022}

MALE_NAMES = [
    "Chinedu", "Emeka", "Adebayo", "Tunde", "Ibrahim", "Musa", "Obinna", "Segun",
    "Ifeanyi", "Kelechi", "Yusuf", "Babajide", "Chukwuemeka", "Abubakar", "Olumide",
    "Uchenna", "Femi", "Sani", "Nnamdi", "Damilare",
]
FEMALE_NAMES = [
    "Ngozi", "Funmilayo", "Aisha", "Chiamaka", "Yetunde", "Zainab", "Amaka", "Folake",
    "Hauwa", "Temitope", "Blessing", "Halima", "Bisola", "Adaeze", "Nkechi", "Fatima",
    "Ifeoma", "Damilola", "Oluwaseun", "Kemi",
]
SURNAMES = [
    "Okafor", "Adeyemi", "Ibrahim", "Okonkwo", "Balogun", "Eze", "Mohammed", "Nwosu",
    "Adeleke", "Bello", "Ogunleye", "Chukwu", "Abdullahi", "Olawale", "Nwachukwu",
    "Usman", "Afolabi", "Obi", "Danjuma", "Akinola", "Okeke", "Lawal", "Onyekachi",
    "Ogundipe", "Suleiman", "Ilori", "Anyanwu", "Garba", "Oyelaran", "Uzor",
]

# Value ranges and probabilities for each kind of student.
PROFILES = {
    "strong": dict(
        tests=(70, 95), absences=(0, 4), failures=[0], studytime=[3, 4],
        goout=[1, 2, 3], health=[3, 4, 5], higher=1.0, internet=0.95, schoolsup=0.1,
        activities=0.7,
    ),
    "average": dict(
        tests=(46, 64), absences=(2, 12), failures=[0, 0, 1], studytime=[2, 3],
        goout=[2, 3, 4], health=[2, 3, 4, 5], higher=0.9, internet=0.8, schoolsup=0.2,
        activities=0.5,
    ),
    "weak": dict(
        tests=(20, 48), absences=(8, 30), failures=[1, 2, 3], studytime=[1, 2],
        goout=[3, 4, 5], health=[1, 2, 3, 4], higher=0.6, internet=0.5, schoolsup=0.3,
        activities=0.3,
    ),
}
PROFILE_MIX = ["strong"] * 3 + ["average"] * 3 + ["weak"] * 2  # ~37% / 37% / 25%


def academic_details(rng, kind):
    p = PROFILES[kind]
    base = rng.uniform(*p["tests"])
    test1 = round(min(100, max(0, base + rng.uniform(-6, 6))))
    test2 = round(min(100, max(0, base + rng.uniform(-6, 6))))
    return {
        "age": rng.randint(16, 24),
        "test1_score": test1,
        "test2_score": test2,
        "absences": rng.randint(*p["absences"]),
        "failures": rng.choice(p["failures"]),
        "studytime": rng.choice(p["studytime"]),
        "traveltime": rng.choice([1, 1, 2, 2, 3, 4]),
        "goout": rng.choice(p["goout"]),
        "health": rng.choice(p["health"]),
        "higher": rng.random() < p["higher"],
        "internet": rng.random() < p["internet"],
        "schoolsup": rng.random() < p["schoolsup"],
        "famsup": rng.random() < 0.6,
        "activities": rng.random() < p["activities"],
    }


def demo_users():
    return User.objects.filter(username__in=NAMED_ACCOUNTS) | User.objects.filter(
        username__startswith=STUDENT_PREFIX
    )


class Command(BaseCommand):
    help = "Create demo accounts and 60 demo students with predictions (use --clear to remove them)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--clear", action="store_true", help="Remove the demo data instead of creating it."
        )

    def handle(self, *args, **options):
        if options["clear"]:
            self.clear()
        else:
            self.seed()

    # ------------------------------------------------------------------
    def clear(self):
        users = demo_users()
        count = users.count()
        users.delete()  # profiles, predictions and results are deleted with them
        self.stdout.write(self.style.SUCCESS(f"Removed {count} demo accounts and their data."))

    # ------------------------------------------------------------------
    def create_user(self, username, first_name, last_name, role, **extra):
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                "first_name": first_name,
                "last_name": last_name,
                "email": f"{username}@{DEMO_EMAIL_DOMAIN}",
                "role": role,
                "is_approved": True,
                **extra,
            },
        )
        if created:
            user.set_password(DEMO_PASSWORD)
            user.save()
        return user, created

    def create_student(self, username, first_name, last_name, sex, department, level,
                       index, details):
        user, created = self.create_user(username, first_name, last_name, User.Role.STUDENT)
        if created or not hasattr(user, "student_profile"):
            code = DEPARTMENTS[department]
            StudentProfile.objects.create(
                user=user,
                matric_number=f"DEMO/{code}/{ENTRY_YEAR[level]}/{index:03d}",
                department=department,
                level=level,
                sex=sex,
                **details,
            )
            user.refresh_from_db()
        return user.student_profile, created

    def ensure_prediction(self, profile):
        if profile.predictions.exists():
            return False
        make_prediction(profile)
        return True

    @transaction.atomic
    def seed(self):
        rng = random.Random(SEED)

        admin, _ = self.create_user("admin_demo", "Demo", "Admin", User.Role.ADMIN)
        lecturer, _ = self.create_user(
            "lecturer_demo", "Demo", "Lecturer", User.Role.LECTURER
        )
        LecturerProfile.objects.get_or_create(
            user=lecturer,
            defaults={"staff_id": "DEMO-STAFF-001", "department": "Computer Science"},
        )

        student_demo, _ = self.create_student(
            "student_demo", "Demo", "Student", "F", "Computer Science", 300, 0,
            academic_details(random.Random(SEED - 1), "average"),
        )
        new_predictions = int(self.ensure_prediction(student_demo))

        created_students = 0
        departments = list(DEPARTMENTS)
        demo_profiles = []
        for i in range(1, NUM_STUDENTS + 1):
            # Generate every student's data even if they exist, so the random
            # sequence (and therefore every student) is the same on each run.
            sex = rng.choice(["M", "F"])
            first_name = rng.choice(MALE_NAMES if sex == "M" else FEMALE_NAMES)
            last_name = rng.choice(SURNAMES)
            department = departments[(i - 1) % len(departments)]
            level = rng.choice([100, 200, 300, 400])
            kind = rng.choice(PROFILE_MIX)
            details = academic_details(rng, kind)

            profile, created = self.create_student(
                f"{STUDENT_PREFIX}{i:02d}", first_name, last_name, sex, department,
                level, i, details,
            )
            created_students += int(created)
            new_predictions += int(self.ensure_prediction(profile))
            demo_profiles.append(profile)

        # Final results for about 15 students, close to their test average.
        results_rng = random.Random(SEED + 1)
        chosen = results_rng.sample(demo_profiles, NUM_RESULTS)
        new_results = 0
        for profile in chosen:
            average = (profile.test1_score + profile.test2_score) / 2
            final_score = round(min(100, max(0, average + results_rng.uniform(-8, 8))), 1)
            _, created = ActualResult.objects.get_or_create(
                student=profile,
                session=SESSION,
                defaults={"final_score": final_score, "entered_by": lecturer},
            )
            new_results += int(created)

        self.stdout.write(self.style.SUCCESS(
            f"Demo data ready: {created_students} new students "
            f"({NUM_STUDENTS} demo students in total), {new_predictions} new predictions, "
            f"{new_results} new final results for {SESSION}."
        ))
        self.stdout.write("")
        self.stdout.write("Demo logins (password for all: " + DEMO_PASSWORD + ")")
        self.stdout.write("  Admin:    admin_demo")
        self.stdout.write("  Lecturer: lecturer_demo  (Computer Science)")
        self.stdout.write("  Student:  student_demo")
