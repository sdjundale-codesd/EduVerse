from django.db import models
from django.conf import settings
from django.db.models import Q

class Exam(models.Model):
    EXAM_TYPES = (
        ('mcq', 'MCQ Only'),
        ('desc', 'Descriptive'),
        ('mix', 'Mix (MCQ + Desc)')
    )
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='exams_created',
    )
    title = models.CharField(max_length=200)
    subject = models.CharField(max_length=100, default='General')
    target_class = models.CharField(max_length=100, blank=True)
    exam_type = models.CharField(max_length=10, choices=EXAM_TYPES, default='mcq')
    is_published = models.BooleanField(
        default=False,
        help_text='Published exams are available to all students.',
    )
    delivery_mode = models.CharField(
        max_length=10,
        choices=(('live', 'Live (one attempt)'), ('recorded', 'Recorded / practice')),
        default='recorded',
    )
    max_attempts = models.PositiveIntegerField(
        null=True,
        blank=True,
        default=2,
        help_text='Leave blank for unlimited attempts. Live exams are limited to one attempt.',
    )
    total_marks = models.IntegerField(default=100)
    passing_marks = models.IntegerField(default=50)
    duration_minutes = models.IntegerField(default=60)
    scheduled_start = models.DateTimeField(null=True, blank=True)
    instructions = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(max_attempts__isnull=True) | Q(max_attempts__gte=1),
                name='exam_max_attempts_positive_or_unlimited',
            ),
        ]

    def __str__(self):
        return self.title

class Question(models.Model):
    SOURCE_TYPES = (
        ('manual', 'Manual'),
        ('pdf', 'PDF'),
        ('text', 'Text'),
        ('image', 'Image OCR'),
    )

    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='questions')
    text = models.TextField()
    q_type = models.CharField(max_length=10, choices=[('mcq', 'MCQ'), ('desc', 'Descriptive')])
    marks = models.IntegerField(default=1)
    source_type = models.CharField(
        max_length=10,
        choices=SOURCE_TYPES,
        default='manual',
    )
    in_paper = models.BooleanField(
        default=True,
        help_text='Whether this question is part of the final exam paper.',
    )
    paper_order = models.PositiveIntegerField(null=True, blank=True)

    def __str__(self):
        return self.text

class Option(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='options')
    text = models.CharField(max_length=200)
    is_correct = models.BooleanField(default=False)

    def __str__(self):
        return self.text