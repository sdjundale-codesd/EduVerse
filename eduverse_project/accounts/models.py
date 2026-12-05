from django.db import models
from django.contrib.auth.models import AbstractUser

class CustomeUser(AbstractUser):
    ROLE_CHOICES=(
        ('teacher','Teacher'),
        ('student','Student'),
    )
    role=models.CharField(max_length=10, choices=ROLE_CHOICES, default='student')
    phone_number=models.CharField(max_length=15, blank=True, null=True)
    student_class=models.CharField(max_length=100, blank=True)
    student_division=models.CharField(max_length=30, blank=True)
    college=models.CharField(max_length=150, blank=True)
    teaching_classes=models.JSONField(default=list, blank=True)
    teaching_subjects=models.JSONField(default=list, blank=True)
    def __str__(self):
        return f"{self.username} ({self.role})"
