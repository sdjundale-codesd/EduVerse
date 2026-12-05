from django.db import models
from django.utils import timezone
from accounts.models import CustomeUser
from exams.models import Exam, Question, Option

class ExamAttempt(models.Model):
    student = models.ForeignKey(CustomeUser, on_delete=models.CASCADE)
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE)
    attempt_number = models.PositiveIntegerField(default=1)
    score = models.IntegerField(default=0)
    tab_switches = models.IntegerField(default=0)
    is_submitted = models.BooleanField(default=False)
    is_graded = models.BooleanField(default=False)
    started_at = models.DateTimeField(default=timezone.now)
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=('student', 'exam', 'attempt_number'),
                name='unique_attempt_number_per_student_exam',
            ),
        ]

class StudentAnswer(models.Model):
    attempt = models.ForeignKey(
        ExamAttempt,
        on_delete=models.CASCADE,
        related_name='answers',
    )
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    selected_option = models.ForeignKey(
        Option,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    descriptive_text = models.TextField(null=True, blank=True)
    correct_answer_text = models.TextField(blank=True)
    awarded_marks = models.PositiveIntegerField(null=True, blank=True)
    is_correct = models.BooleanField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=('attempt', 'question'),
                name='unique_answer_per_attempt_question',
            ),
        ]
