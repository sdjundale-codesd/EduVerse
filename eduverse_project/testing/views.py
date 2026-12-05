import json
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from accounts.decorators import student_required
from exams.models import Exam, Option, Question
from exams.utils import is_exam_ready

from .models import ExamAttempt, StudentAnswer


def _api_student_required(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Please log in to continue.'}, status=401)
    if request.user.role != 'student':
        return JsonResponse({'error': 'Student access is required.'}, status=403)
    return None


def _exam_attempt_limit(exam):
    if exam.delivery_mode == 'live' or exam.teacher_id is None:
        return 1 if exam.delivery_mode == 'live' else None
    return exam.max_attempts


def _attempt_deadline(attempt):
    return attempt.started_at + timedelta(minutes=attempt.exam.duration_minutes)


def _question_list(exam):
    return list(
        Question.objects.filter(exam=exam, in_paper=True)
        .prefetch_related('options')
        .order_by('paper_order', 'pk')
    )


def _result_payload(attempt):
    questions = _question_list(attempt.exam)
    answers = {
        answer.question_id: answer
        for answer in StudentAnswer.objects.filter(
            attempt=attempt,
            question__exam=attempt.exam,
        ).select_related('selected_option')
    }
    question_results = []
    for question in questions:
        answer = answers.get(question.pk)
        correct_option = question.options.filter(is_correct=True).first()
        question_results.append({
            'question_id': question.pk,
            'question': question.text,
            'question_type': question.q_type,
            'selected_option_id': answer.selected_option_id if answer else None,
            'selected_answer': (
                answer.selected_option.text
                if answer and answer.selected_option_id
                else answer.descriptive_text
                if answer and answer.descriptive_text
                else ''
            ),
            'correct_option_id': correct_option.pk if correct_option else None,
            'correct_answer': (
                answer.correct_answer_text
                if answer and answer.correct_answer_text
                else correct_option.text if correct_option else ''
            ),
            'is_correct': answer.is_correct if answer else (
                False if question.q_type == 'mcq' else None
            ),
            'awarded_marks': answer.awarded_marks if answer else (
                0 if question.q_type == 'mcq' else None
            ),
            'max_marks': question.marks,
        })
    return {
        'attempt_id': attempt.pk,
        'attempt_number': attempt.attempt_number,
        'score': attempt.score,
        'total_marks': attempt.exam.total_marks,
        'passing_marks': attempt.exam.passing_marks,
        'passed': (
            attempt.score >= attempt.exam.passing_marks
            if attempt.is_graded
            else None
        ),
        'is_graded': attempt.is_graded,
        'tab_switches': attempt.tab_switches,
        'submitted_at': attempt.submitted_at.isoformat() if attempt.submitted_at else None,
        'duration_seconds': max(
            0,
            int(((attempt.submitted_at or timezone.now()) - attempt.started_at).total_seconds()),
        ),
        'questions': question_results,
    }


def _submit_attempt(attempt, questions):
    answer_by_question = {
        answer.question_id: answer
        for answer in StudentAnswer.objects.filter(
            attempt=attempt,
            question__exam=attempt.exam,
        ).select_related('selected_option')
    }
    score = 0
    for question in questions:
        answer = answer_by_question.get(question.pk)
        if question.q_type == 'mcq':
            correct_option = question.options.filter(is_correct=True).first()
            correct = bool(
                answer
                and answer.selected_option_id
                and answer.selected_option.question_id == question.pk
                and answer.selected_option.is_correct
            )
            awarded_marks = question.marks if correct else 0
            score += awarded_marks
            if answer is None:
                answer = StudentAnswer(attempt=attempt, question=question)
            answer.awarded_marks = awarded_marks
            answer.is_correct = correct
            answer.correct_answer_text = correct_option.text if correct_option else ''
            answer.save()
        elif answer is None:
            StudentAnswer.objects.create(
                attempt=attempt,
                question=question,
                awarded_marks=None,
                is_correct=None,
                correct_answer_text='',
            )
        else:
            answer.awarded_marks = None
            answer.is_correct = None
            answer.correct_answer_text = ''
            answer.save(update_fields=(
                'awarded_marks',
                'is_correct',
                'correct_answer_text',
            ))

    attempt.score = score
    attempt.is_graded = all(question.q_type == 'mcq' for question in questions)
    attempt.is_submitted = True
    attempt.submitted_at = timezone.now()
    attempt.save(update_fields=('score', 'is_graded', 'is_submitted', 'submitted_at'))


def _parse_answer_payload(request, questions):
    try:
        payload = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None, 'Invalid answer data.'
    submitted_answers = payload.get('answers') if isinstance(payload, dict) else None
    if not isinstance(submitted_answers, dict):
        return None, 'Answer data must be provided as an object.'

    questions_by_id = {str(question.pk): question for question in questions}
    if any(question_id not in questions_by_id for question_id in submitted_answers):
        return None, 'The submitted answers include a question outside this exam.'

    answers = []
    for question_id, selected_option_id in submitted_answers.items():
        question = questions_by_id[question_id]
        if question.q_type == 'desc':
            if not isinstance(selected_option_id, str):
                return None, 'Descriptive answers must be text.'
            if len(selected_option_id) > 10000:
                return None, 'A descriptive answer is too long.'
            answers.append((question, None, selected_option_id.strip()))
            continue
        if selected_option_id in (None, ''):
            answers.append((question, None, ''))
            continue
        if isinstance(selected_option_id, bool) or not str(selected_option_id).isdigit():
            return None, 'One or more selected options are invalid.'
        try:
            option = Option.objects.get(pk=selected_option_id, question=question)
        except (Option.DoesNotExist, TypeError, ValueError):
            return None, 'One or more selected options do not belong to their question.'
        answers.append((question, option, ''))
    return answers, None


def _save_answers(attempt, answers):
    for question, selected_option, descriptive_text in answers:
        StudentAnswer.objects.update_or_create(
            attempt=attempt,
            question=question,
            defaults={
                'selected_option': selected_option,
                'descriptive_text': descriptive_text,
                'awarded_marks': None,
                'is_correct': None,
                'correct_answer_text': '',
            },
        )


@student_required
def exam_hub(request):
    selected_exam_id = request.GET.get('exam', '')
    return render(request, 'testing/exam_hub.html', {
        'selected_exam_id': selected_exam_id,
    })


@student_required
def take_exam(request, exam_id):
    get_object_or_404(Exam, pk=exam_id)
    return redirect(f"{reverse('exam_hub')}?exam={exam_id}")


@require_GET
def exam_list_api(request):
    access_error = _api_student_required(request)
    if access_error:
        return access_error

    active_exam_ids = ExamAttempt.objects.filter(
        student=request.user,
        is_submitted=False,
    ).values_list('exam_id', flat=True)
    exams = (
        Exam.objects.filter(Q(is_published=True) | Q(pk__in=active_exam_ids))
        .select_related('teacher')
        .order_by('-created_at')
    )
    response_exams = []
    for exam in exams:
        questions = _question_list(exam)
        if not is_exam_ready(exam, questions):
            continue
        attempts = ExamAttempt.objects.filter(
            student=request.user,
            exam=exam,
        ).order_by('-attempt_number')
        latest_attempt = attempts.first()
        limit = _exam_attempt_limit(exam)
        attempt_count = attempts.count()
        is_scheduled = bool(
            exam.delivery_mode == 'live'
            and exam.scheduled_start
            and timezone.now() < exam.scheduled_start
        )
        can_attempt = (limit is None or attempt_count < limit) and not is_scheduled
        response_exams.append({
            'id': exam.pk,
            'title': exam.title,
            'subject': exam.subject,
            'target_class': exam.target_class,
            'scheduled_start': (
                exam.scheduled_start.isoformat()
                if exam.scheduled_start
                else None
            ),
            'is_scheduled': is_scheduled,
            'duration_minutes': exam.duration_minutes,
            'total_marks': exam.total_marks,
            'passing_marks': exam.passing_marks,
            'question_count': len(questions),
            'delivery_mode': exam.delivery_mode,
            'exam_type': exam.exam_type,
            'attempt_count': attempt_count,
            'attempt_limit': limit,
            'can_attempt': can_attempt,
            'attempt_limit_reached': (
                limit is not None and attempt_count >= limit
            ),
            'in_progress': bool(latest_attempt and not latest_attempt.is_submitted),
            'latest_score': latest_attempt.score if latest_attempt and latest_attempt.is_submitted else None,
            'latest_attempt_number': latest_attempt.attempt_number if latest_attempt else None,
            'latest_attempt_id': latest_attempt.pk if latest_attempt and latest_attempt.is_submitted else None,
        })
    return JsonResponse({'exams': response_exams})


def _attempt_question_payload(attempt, questions):
    saved_answers = {
        answer.question_id: answer
        for answer in StudentAnswer.objects.filter(
            attempt=attempt,
            question__exam=attempt.exam,
        )
    }
    return {
        'attempt_id': attempt.pk,
        'attempt_number': attempt.attempt_number,
        'started_at': attempt.started_at.isoformat(),
        'deadline': _attempt_deadline(attempt).isoformat(),
        'remaining_seconds': max(
            0,
            int((_attempt_deadline(attempt) - timezone.now()).total_seconds()),
        ),
        'exam': {
            'id': attempt.exam_id,
            'title': attempt.exam.title,
            'exam_type': attempt.exam.exam_type,
            'delivery_mode': attempt.exam.delivery_mode,
            'duration_minutes': attempt.exam.duration_minutes,
            'total_marks': attempt.exam.total_marks,
            'passing_marks': attempt.exam.passing_marks,
            'instructions': attempt.exam.instructions,
        },
        'questions': [
            {
                'id': question.pk,
                'text': question.text,
                'question_type': question.q_type,
                'marks': question.marks,
                'selected_option_id': (
                    saved_answers[question.pk].selected_option_id
                    if question.pk in saved_answers
                    else None
                ),
                'descriptive_text': (
                    saved_answers[question.pk].descriptive_text
                    if question.q_type == 'desc' and question.pk in saved_answers
                    else ''
                ),
                'options': [
                    {'id': option.pk, 'text': option.text}
                    for option in question.options.all()
                ],
            }
            for question in questions
        ],
    }


@require_POST
def start_exam_api(request, exam_id):
    access_error = _api_student_required(request)
    if access_error:
        return access_error

    with transaction.atomic():
        exam = get_object_or_404(
            Exam.objects.select_for_update(),
            pk=exam_id,
        )
        attempts = ExamAttempt.objects.select_for_update().filter(
            student=request.user,
            exam=exam,
        ).order_by('-attempt_number')
        latest_attempt = attempts.first()
        has_active_attempt = latest_attempt and not latest_attempt.is_submitted

        if not has_active_attempt:
            if not exam.is_published:
                return JsonResponse({'error': 'This exam is not currently available.'}, status=404)
            if (
                exam.delivery_mode == 'live'
                and exam.scheduled_start
                and timezone.now() < exam.scheduled_start
            ):
                return JsonResponse({
                    'error': (
                        'This timed exam opens at '
                        f'{timezone.localtime(exam.scheduled_start).strftime("%b %d, %Y at %I:%M %p %Z")}.'
                    ),
                    'available_at': exam.scheduled_start.isoformat(),
                }, status=409)

        questions = _question_list(exam)
        if not is_exam_ready(exam, questions):
            return JsonResponse(
                {'error': 'This exam is not ready. Check its questions and MCQ answer options.'},
                status=400,
            )

        if latest_attempt and not latest_attempt.is_submitted:
            if timezone.now() >= _attempt_deadline(latest_attempt):
                _submit_attempt(latest_attempt, questions)
                return JsonResponse({
                    'submitted': True,
                    'result': _result_payload(latest_attempt),
                    'message': 'Time ended. Your saved answers were submitted.',
                })
            return JsonResponse(_attempt_question_payload(latest_attempt, questions))

        attempt_count = attempts.count()
        attempt_limit = _exam_attempt_limit(exam)
        if attempt_limit is not None and attempt_count >= attempt_limit:
            return JsonResponse({
                'error': 'You have used all allowed attempts for this exam.',
                'attempt_limit': attempt_limit,
                'attempt_count': attempt_count,
                'result': _result_payload(latest_attempt) if latest_attempt else None,
            }, status=409)

        attempt = ExamAttempt.objects.create(
            student=request.user,
            exam=exam,
            attempt_number=attempt_count + 1,
        )
        return JsonResponse(_attempt_question_payload(attempt, questions))


@require_POST
def save_attempt_api(request, attempt_id):
    access_error = _api_student_required(request)
    if access_error:
        return access_error

    with transaction.atomic():
        attempt = get_object_or_404(
            ExamAttempt.objects.select_for_update().select_related('exam').filter(
                student=request.user,
            ),
            pk=attempt_id,
        )
        if attempt.is_submitted:
            return JsonResponse({'error': 'This attempt has already been submitted.'}, status=409)
        questions = _question_list(attempt.exam)
        if timezone.now() >= _attempt_deadline(attempt):
            _submit_attempt(attempt, questions)
            return JsonResponse({
                'submitted': True,
                'result': _result_payload(attempt),
                'message': 'Time ended. Your saved answers were submitted.',
                'timed_out': True,
            })

        answers, error = _parse_answer_payload(request, questions)
        if error:
            return JsonResponse({'error': error}, status=400)
        _save_answers(attempt, answers)
        return JsonResponse({'saved': True})


@require_POST
def submit_attempt_api(request, attempt_id):
    access_error = _api_student_required(request)
    if access_error:
        return access_error

    with transaction.atomic():
        attempt = get_object_or_404(
            ExamAttempt.objects.select_for_update().select_related('exam').filter(
                student=request.user,
            ),
            pk=attempt_id,
        )
        if attempt.is_submitted:
            return JsonResponse({'result': _result_payload(attempt)})

        questions = _question_list(attempt.exam)
        tab_switch_detected = request.headers.get('X-Exam-Tab-Switch') == 'true'
        if timezone.now() >= _attempt_deadline(attempt):
            if tab_switch_detected:
                attempt.tab_switches += 1
                attempt.save(update_fields=('tab_switches',))
            _submit_attempt(attempt, questions)
            return JsonResponse({
                'result': _result_payload(attempt),
                'message': 'Time ended. Your saved answers were submitted.',
                'timed_out': True,
            })
        answers, error = _parse_answer_payload(request, questions)
        if error:
            return JsonResponse({'error': error}, status=400)
        _save_answers(attempt, answers)
        if tab_switch_detected:
            attempt.tab_switches += 1
            attempt.save(update_fields=('tab_switches',))
        _submit_attempt(attempt, questions)
        return JsonResponse({'result': _result_payload(attempt)})


@require_GET
def attempt_result_api(request, attempt_id):
    access_error = _api_student_required(request)
    if access_error:
        return access_error
    attempt = get_object_or_404(
        ExamAttempt.objects.select_related('exam').filter(
            student=request.user,
            is_submitted=True,
        ),
        pk=attempt_id,
    )
    return JsonResponse({'result': _result_payload(attempt)})
