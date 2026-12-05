import logging
from smtplib import SMTPException

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.core.mail import EmailMessage
from django.db.models import Avg, Count, ExpressionWrapper, F, FloatField, Q
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from .decorators import student_required, teacher_required
from .forms import (
    ContactForm,
    CustomeUserCreationForm,
    ProfilePasswordChangeForm,
    ProfileSettingsForm,
    UserLoginForm,
)
from exams.models import Exam
from exams.utils import is_exam_ready
from testing.models import ExamAttempt

logger = logging.getLogger(__name__)


def home(request):
    return render(request, 'accounts/home.html')

def register(request):
    if request.method == 'POST':
        form = CustomeUserCreationForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('home')
    else:
        form = CustomeUserCreationForm()
    return render(request, 'accounts/register.html', {'form': form})

def user_login(request):
    if request.method == 'POST':
        form = UserLoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            redirect_to = request.POST.get('next', '')
            if redirect_to and url_has_allowed_host_and_scheme(
                redirect_to,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(redirect_to)
            if user.role == 'teacher':
                return redirect('teacher_dashboard')
            elif user.role == 'student':
                return redirect('student_dashboard')
            else:
                print("==============================")
                print("FORM ERRORS:", form.errors)
                print("NON-FIELD ERRORS:", form.non_field_errors())
                print("==============================")
    else:
        form = UserLoginForm()
    return render(request, 'accounts/login.html', {
        'form': form,
        'next': request.POST.get('next', request.GET.get('next', '')),
    })

def logout_user(request):
    logout(request)
    return redirect('login') 

@teacher_required
def teacher_dashboard(request):
    # लॉग-इन असलेल्या शिक्षकाने बनवलेल्या एकूण परीक्षा मोजणे
    teacher_exams = Exam.objects.filter(teacher=request.user).annotate(
        paper_question_count=Count('questions', filter=Q(questions__in_paper=True)),
    ).order_by('-created_at', '-pk')
    recent_exams = list(teacher_exams[:5])
    exam_ids_with_attempts = set(
        ExamAttempt.objects.filter(exam__teacher=request.user)
        .values_list('exam_id', flat=True)
        .distinct()
    )
    for exam in recent_exams:
        exam.publish_ready = is_exam_ready(exam)
        exam.has_attempts = exam.pk in exam_ids_with_attempts

    context = {
        'published_exams': teacher_exams.filter(is_published=True).count(),
        'draft_exams': teacher_exams.filter(is_published=False).count(),
        'pending_reviews': ExamAttempt.objects.filter(
            exam__teacher=request.user,
            is_submitted=True,
            is_graded=False,
        ).count(),
        'recent_exams': recent_exams,
    }
    return render(request, 'accounts/teacher_dashboard.html', context)

@student_required
def student_dashboard(request):
    active_exam_ids = ExamAttempt.objects.filter(
        student=request.user,
        is_submitted=False,
    ).values_list('exam_id', flat=True)
    exams = (
        Exam.objects.filter(Q(is_published=True) | Q(pk__in=active_exam_ids))
        .annotate(
            question_count=Count(
                'questions',
                filter=Q(questions__in_paper=True),
            )
        )
        .prefetch_related('questions__options')
        .order_by('-created_at')
    )
    student_attempts = ExamAttempt.objects.filter(
        student=request.user,
    ).order_by('exam_id', 'attempt_number')
    submitted_attempts = student_attempts.filter(is_submitted=True)
    graded_attempts = submitted_attempts.filter(is_graded=True)
    attempts_by_exam = {
        attempt.exam_id: attempt
        for attempt in student_attempts.select_related('exam')
    }
    for exam in exams:
        exam.attempt = attempts_by_exam.get(exam.pk)
        questions = list(exam.questions.filter(in_paper=True))
        exam.is_attemptable = is_exam_ready(exam, questions)
        exam.is_scheduled = bool(
            exam.delivery_mode == 'live'
            and exam.scheduled_start
            and timezone.now() < exam.scheduled_start
            and not (exam.attempt and not exam.attempt.is_submitted)
        )
    average_score = graded_attempts.filter(
        exam__total_marks__gt=0,
    ).aggregate(
        average=Avg(
            ExpressionWrapper(
                F('score') * 100.0 / F('exam__total_marks'),
                output_field=FloatField(),
            ),
        ),
    )['average']
    average_score = round(average_score) if average_score is not None else 0
    recent_attempts = list(
        student_attempts.select_related('exam').order_by('-pk')[:6]
    )
    for attempt in recent_attempts:
        attempt.score_percentage = (
            round(attempt.score * 100 / attempt.exam.total_marks)
            if attempt.is_submitted and attempt.is_graded and attempt.exam.total_marks > 0
            else 0
        )
        if not attempt.is_submitted:
            attempt.result_status = 'pending'
            attempt.result_label = 'In progress'
            attempt.score_display = '—'
        elif not attempt.is_graded:
            attempt.result_status = 'pending'
            attempt.result_label = 'Awaiting manual review'
            attempt.score_display = 'Pending review'
        elif attempt.score >= attempt.exam.passing_marks:
            attempt.result_status = 'passed'
            attempt.result_label = 'Passed'
            attempt.score_display = f'{attempt.score} / {attempt.exam.total_marks}'
        else:
            attempt.result_status = 'failed'
            attempt.result_label = 'Keep practicing'
            attempt.score_display = f'{attempt.score} / {attempt.exam.total_marks}'

    return render(request, 'accounts/student_dashboard.html', {
        'exams': exams,
        'total_exams': exams.count(),
        'completed_exams': submitted_attempts.count(),
        'average_score': average_score,
        'recent_attempts': recent_attempts,
    })


@login_required
def profile_settings(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        active_section = {
            'change_password': 'security',
            'update_academic': 'academic',
        }.get(action, 'personal')
    else:
        requested_section = request.GET.get('section', 'personal')
        active_section = (
            requested_section
            if requested_section in {'personal', 'academic', 'security', 'appearance'}
            else 'personal'
        )

    if request.method == 'POST' and active_section == 'security':
        profile_form = ProfileSettingsForm(instance=request.user, section='personal')
        academic_form = ProfileSettingsForm(instance=request.user, section='academic')
        password_form = ProfilePasswordChangeForm(request.user, request.POST)
        if password_form.is_valid():
            user = password_form.save()
            update_session_auth_hash(request, user)
            messages.success(request, 'Your password has been changed.')
            return redirect('profile_settings')
    elif request.method == 'POST' and active_section == 'personal':
        profile_form = ProfileSettingsForm(
            request.POST, instance=request.user, section='personal',
        )
        academic_form = ProfileSettingsForm(instance=request.user, section='academic')
        password_form = ProfilePasswordChangeForm(request.user)
        if profile_form.is_valid():
            profile_form.save()
            messages.success(request, 'Your profile has been updated.')
            return redirect('profile_settings')
    elif request.method == 'POST' and active_section == 'academic':
        profile_form = ProfileSettingsForm(instance=request.user, section='personal')
        academic_form = ProfileSettingsForm(
            request.POST, instance=request.user, section='academic',
        )
        password_form = ProfilePasswordChangeForm(request.user)
        if academic_form.is_valid():
            academic_form.save()
            messages.success(request, 'Your academic information has been updated.')
            return redirect(f'{request.path}?section=academic')
    else:
        profile_form = ProfileSettingsForm(instance=request.user, section='personal')
        academic_form = ProfileSettingsForm(instance=request.user, section='academic')
        password_form = ProfilePasswordChangeForm(request.user)

    return render(request, 'accounts/profile_settings.html', {
        'profile_form': profile_form,
        'academic_form': academic_form,
        'password_form': password_form,
        'active_section': active_section,
        'profile_completion': round(
            sum(bool(value) for value in (
                request.user.first_name,
                request.user.last_name,
                request.user.email,
                request.user.phone_number,
                request.user.college,
                *(
                    (request.user.student_class, request.user.student_division)
                    if request.user.role == 'student'
                    else (request.user.teaching_classes, request.user.teaching_subjects)
                ),
            )) / 7 * 100
        ),
    })


def about(request):
    return render(request, 'accounts/about.html')


def contact(request):
    if request.method == 'POST':
        form = ContactForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            try:
                EmailMessage(
                    subject=f"EduVerse contact: {data['subject']}",
                    body=(
                        f"Name: {data['name']}\n"
                        f"Email: {data['email']}\n\n"
                        f"{data['message']}"
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    to=['support@eduverse.com'],
                    reply_to=[data['email']],
                ).send(fail_silently=False)
            except (OSError, SMTPException):
                logger.exception('Could not send an EduVerse contact message.')
                messages.error(
                    request,
                    'Your message could not be sent right now. Please try again later or email support@eduverse.com.',
                )
            else:
                messages.success(request, 'Thanks for reaching out. Your message has been sent.')
                return redirect('contact')
    else:
        form = ContactForm()
    return render(request, 'accounts/contact.html', {'form': form})


def privacy_policy(request):
    return render(request, 'accounts/privacy_policy.html')


def terms_of_service(request):
    return render(request, 'accounts/terms_of_service.html')


def terms(request):
    return terms_of_service(request)


def faq(request):
    return render(request, 'accounts/faq.html')
