from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        LECTURER = "LECTURER", "Lecturer"
        STUDENT = "STUDENT", "Student"

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)
    # Students are auto-approved; lecturers need admin approval.
    is_approved = models.BooleanField(default=False)
    # Set once the user has finished or closed the first-login dashboard tour.
    has_seen_tour = models.BooleanField(default=False)

    @property
    def is_admin_role(self):
        return self.role == self.Role.ADMIN

    @property
    def is_lecturer(self):
        return self.role == self.Role.LECTURER

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = self.Role.ADMIN
            self.is_approved = True
        if self.role == self.Role.STUDENT:
            self.is_approved = True
        super().save(*args, **kwargs)
