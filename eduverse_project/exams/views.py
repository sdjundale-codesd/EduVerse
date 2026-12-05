from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from accounts.decorators import teacher_required
from testing.models import ExamAttempt, StudentAnswer
from .forms import ExamForm, QuestionForm, SmartQuestionGenerationForm
from .models import Exam, Option, Question
from .smart_generation import (
    QuestionImportError,
    generate_questions,
    read_uploaded_file,
)
from .utils import is_exam_ready


def _toggle_exam_publication(request, redirect_name):
    with transaction.atomic():
        exam = get_object_or_404(
            Exam.objects.select_for_update().filter(teacher=request.user),
            pk=request.POST.get('exam_id'),
        )
        if exam.is_published:
            exam.is_published = False
            exam.save(update_fields=('is_published',))
            messages.success(
                request,
                f'"{exam.title}" is now unpublished and hidden from students.',
            )
        elif is_exam_ready(exam):
            exam.is_published = True
            exam.save(update_fields=('is_published',))
            messages.success(
                request,
                f'"{exam.title}" is now published for all students.',
            )
        else:
            messages.error(
                request,
                f'"{exam.title}" cannot be published yet. Make sure question marks add up to '
                f'{exam.total_marks}, question types match the exam, and every MCQ has one correct answer.',
            )
    return redirect(redirect_name)


def _teacher_exam_cards(teacher):
    exams = list(
        Exam.objects.filter(teacher=teacher)
        .annotate(paper_question_count=Count('questions', filter=Q(questions__in_paper=True)))
        .order_by('-created_at', '-pk')
    )
    exam_ids_with_attempts = set(
        ExamAttempt.objects.filter(exam__teacher=teacher)
        .values_list('exam_id', flat=True)
        .distinct()
    )
    for exam in exams:
        exam.publish_ready = is_exam_ready(exam)
        exam.has_attempts = exam.pk in exam_ids_with_attempts
    return exams


@teacher_required
def exam_list(request):
    if request.method == 'POST' and request.POST.get('action') == 'toggle_exam_publication':
        return _toggle_exam_publication(request, 'exam_list')

    if request.method == 'POST' and request.POST.get('action') == 'delete_exam':
        with transaction.atomic():
            exam = get_object_or_404(
                Exam.objects.select_for_update().filter(teacher=request.user),
                pk=request.POST.get('exam_id'),
            )
            if ExamAttempt.objects.filter(exam=exam).exists():
                messages.error(
                    request,
                    'This exam cannot be deleted because student attempts already exist. Unpublish it instead.',
                )
            else:
                title = exam.title
                exam.delete()
                messages.success(request, f'"{title}" and its questions were deleted.')
        return redirect('exam_list')

    exams = _teacher_exam_cards(request.user)
    return render(request, 'exams/exam_list.html', {
        'exams': exams,
        'published_count': sum(exam.is_published for exam in exams),
        'draft_count': sum(not exam.is_published for exam in exams),
        'current_page': 'exam_list',
    })


@teacher_required
def create_exam(request):
    if request.method == 'POST' and request.POST.get('action') == 'toggle_exam_publication':
        return _toggle_exam_publication(request, 'exam_list')

    exam_id = (
        request.POST.get('exam_id')
        if request.method == 'POST'
        else request.GET.get('edit')
    )
    exam_to_edit = (
        get_object_or_404(Exam, pk=exam_id, teacher=request.user)
        if exam_id
        else None
    )

    if request.method == 'POST' and request.POST.get('action') == 'delete_exam':
        with transaction.atomic():
            exam = get_object_or_404(
                Exam.objects.select_for_update().filter(teacher=request.user),
                pk=request.POST.get('exam_id'),
            )
            if ExamAttempt.objects.filter(exam=exam).exists():
                messages.error(
                    request,
                    'This exam cannot be deleted because student attempts already exist. Unpublish it instead.',
                )
            else:
                title = exam.title
                exam.delete()
                messages.success(request, f'"{title}" and its questions were deleted.')
        return redirect('exam_list')

    if request.method == 'POST':
        if exam_to_edit and ExamAttempt.objects.filter(exam=exam_to_edit).exists():
            messages.error(
                request,
                'Exam settings cannot be changed after student attempts have started.',
            )
            return redirect('exam_list')
        form = ExamForm(request.POST, instance=exam_to_edit)
        if form.is_valid():
            with transaction.atomic():
                if exam_to_edit:
                    exam = Exam.objects.select_for_update().get(
                        pk=exam_to_edit.pk,
                        teacher=request.user,
                    )
                    if ExamAttempt.objects.filter(exam=exam).exists():
                        messages.error(
                            request,
                            'Exam settings cannot be changed after student attempts have started.',
                        )
                        return redirect('exam_list')
                    was_published = exam.is_published
                else:
                    was_published = False
                exam = form.save(commit=False)
                if not exam_to_edit:
                    exam.teacher = request.user
                if was_published:
                    exam.is_published = False
                exam.save()
            if exam_to_edit:
                messages.success(
                    request,
                    f'"{exam.title}" settings were updated.'
                    + (' The exam was unpublished; review it before publishing again.' if was_published else ''),
                )
            else:
                messages.success(
                    request,
                    f'"{exam.title}" was saved as a draft. Add questions to continue setup.',
                )
            if exam_to_edit:
                return redirect('exam_list')
            return redirect(f'{reverse("manage_questions")}?exam={exam.pk}')
    else:
        form = ExamForm(instance=exam_to_edit)

    return render(request, 'exams/create_exam.html', {
        'form': form,
        'editing_exam': exam_to_edit,
        'time_zone': timezone.get_default_timezone_name(),
        'current_page': 'create_exam',
    })


@teacher_required
def exam_preview(request, exam_id):
    exam = get_object_or_404(Exam, pk=exam_id, teacher=request.user)
    questions = list(
        exam.questions.filter(in_paper=True)
        .prefetch_related('options')
        .order_by('paper_order', 'pk')
    )
    return render(request, 'exams/exam_preview.html', {
        'exam': exam,
        'questions': questions,
        'paper_total_marks': sum(question.marks for question in questions),
        'preview_ready': is_exam_ready(exam),
        'has_attempts': ExamAttempt.objects.filter(exam=exam).exists(),
        'current_page': 'manage_questions',
    })


@teacher_required
def manage_questions(request):
    question_to_edit = None
    requested_exam_id = (
        request.POST.get('exam_id') or request.POST.get('exam')
        if request.method == 'POST'
        else request.GET.get('exam')
    )
    question_id = request.POST.get('question_id') if request.method == 'POST' else request.GET.get('edit')
    if question_id:
        question_to_edit = get_object_or_404(
            Question.objects.select_related('exam').filter(exam__teacher=request.user),
            pk=question_id,
        )
        if (
            request.POST.get('action') != 'delete_question'
            and ExamAttempt.objects.filter(exam=question_to_edit.exam).exists()
        ):
            messages.error(
                request,
                'Questions cannot be edited after student attempts have started.',
            )
            return redirect(f'{request.path}?exam={question_to_edit.exam_id}')

    if request.method == 'GET' and not requested_exam_id:
        default_exam = (
            question_to_edit.exam
            if question_to_edit
            else Exam.objects.filter(teacher=request.user)
            .order_by('-created_at', '-pk')
            .first()
        )
        if default_exam:
            query = f'?exam={default_exam.pk}'
            if question_to_edit:
                query += f'&edit={question_to_edit.pk}'
            return redirect(f'{request.path}{query}')

    if request.method == 'POST' and request.POST.get('action') == 'clear_generated_pool':
        exam = get_object_or_404(
            Exam.objects.filter(teacher=request.user),
            pk=request.POST.get('exam_id'),
        )
        with transaction.atomic():
            exam = Exam.objects.select_for_update().get(
                pk=exam.pk,
                teacher=request.user,
            )
            if ExamAttempt.objects.filter(exam=exam).exists():
                messages.error(
                    request,
                    'Generated questions cannot be cleared after student attempts have started.',
                )
            else:
                generated_pool = Question.objects.filter(
                    exam=exam,
                    in_paper=False,
                    source_type__in=('pdf', 'text', 'image'),
                )
                cleared_count = generated_pool.count()
                generated_pool.delete()
                if cleared_count:
                    messages.success(
                        request,
                        f'Cleared {cleared_count} generated question(s) from Section A. '
                        'Questions already in Section B were kept.',
                    )
                else:
                    messages.info(request, 'There are no generated questions left to clear in Section A.')
        return redirect(f'{request.path}?exam={exam.pk}')

    if request.method == 'POST' and request.POST.get('action') == 'save_paper_order':
        exam = get_object_or_404(
            Exam.objects.filter(teacher=request.user),
            pk=request.POST.get('exam_id'),
        )
        raw_question_ids = request.POST.getlist('question_ids')
        try:
            question_ids = [int(question_id) for question_id in raw_question_ids]
        except ValueError:
            messages.error(request, 'The question order contained an invalid question.')
            return redirect(f'{request.path}?exam={exam.pk}')
        if not question_ids or len(question_ids) != len(set(question_ids)):
            messages.error(request, 'Add at least one question and remove duplicate entries.')
            return redirect(f'{request.path}?exam={exam.pk}')

        with transaction.atomic():
            exam = Exam.objects.select_for_update().get(
                pk=exam.pk,
                teacher=request.user,
            )
            if ExamAttempt.objects.filter(exam=exam).exists():
                messages.error(
                    request,
                    'This paper cannot be rearranged after student attempts have started.',
                )
                return redirect(f'{request.path}?exam={exam.pk}')

            submitted_questions = list(
                Question.objects.filter(
                    exam=exam,
                    pk__in=question_ids,
                )
            )
            if len(submitted_questions) != len(question_ids):
                messages.error(
                    request,
                    'One or more selected questions do not belong to this exam.',
                )
                return redirect(f'{request.path}?exam={exam.pk}')
            manual_question_ids = set(
                exam.questions.filter(source_type='manual').values_list(
                    'pk',
                    flat=True,
                )
            )
            if not manual_question_ids.issubset(question_ids):
                messages.error(
                    request,
                    'Keep the manual questions in the final paper. Only generated questions can be returned to Section A.',
                )
                return redirect(f'{request.path}?exam={exam.pk}')

            Question.objects.filter(exam=exam).update(
                in_paper=False,
                paper_order=None,
            )
            questions_by_id = {question.pk: question for question in submitted_questions}
            for order, selected_id in enumerate(question_ids, start=1):
                question = questions_by_id[selected_id]
                question.in_paper = True
                question.paper_order = order
                question.save(update_fields=('in_paper', 'paper_order'))

            was_published = exam.is_published
            if was_published:
                exam.is_published = False
                exam.save(update_fields=('is_published',))

        messages.success(
            request,
            f'Saved the question paper order for {exam.title}. '
            + (
                'The exam was unpublished; review it before publishing again.'
                if was_published
                else 'Review it and publish when ready.'
            ),
        )
        return redirect(f'{request.path}?exam={exam.pk}')

    if request.method == 'POST' and request.POST.get('action') == 'toggle_exam_publication':
        return _toggle_exam_publication(request, 'manage_questions')

    if request.method == 'POST' and request.POST.get('action') == 'delete_question':
        question = get_object_or_404(
            Question.objects.filter(exam__teacher=request.user),
            pk=request.POST.get('question_id'),
        )
        exam_id = question.exam_id
        with transaction.atomic():
            exam = Exam.objects.select_for_update().get(
                pk=exam_id,
                teacher=request.user,
            )
            if ExamAttempt.objects.filter(exam=exam).exists():
                messages.error(
                    request,
                    'Questions cannot be deleted after student attempts have started.',
                )
                return redirect(f'{request.path}?exam={exam.pk}')
            was_published = exam.is_published and question.in_paper
            if was_published:
                exam.is_published = False
                exam.save(update_fields=('is_published',))
            question.delete()
        if was_published:
            messages.success(
                request,
                'Question deleted. Its exam was unpublished; review it and publish again when it is ready.',
            )
        else:
            messages.success(request, 'Question deleted successfully.')
        return redirect(f'{request.path}?exam={exam_id}')

    is_generation_post = (
        request.method == 'POST'
        and request.POST.get('action') == 'generate_questions'
    )
    generation_form = SmartQuestionGenerationForm(
        request.POST if is_generation_post else None,
        request.FILES if is_generation_post else None,
        teacher=request.user,
        initial={'exam': requested_exam_id} if not is_generation_post and requested_exam_id else None,
    )
    if is_generation_post:
        if generation_form.is_valid():
            exam = generation_form.cleaned_data['exam']
            source_type = generation_form.cleaned_data['source_type']
            try:
                if source_type == 'text':
                    source_text = generation_form.cleaned_data['source_text']
                    file_content = None
                    mime_type = ''
                else:
                    source_text = ''
                    uploaded_file = generation_form.cleaned_data['source_file']
                    file_content = read_uploaded_file(uploaded_file)
                    extension = uploaded_file.name.rsplit('.', 1)[-1].lower()
                    mime_type = (
                        'application/pdf'
                        if source_type == 'pdf'
                        else {
                            'jpg': 'image/jpeg',
                            'jpeg': 'image/jpeg',
                            'png': 'image/png',
                            'webp': 'image/webp',
                        }[extension]
                    )

                generated_questions = generate_questions(
                    exam_type=exam.exam_type,
                    source_type=source_type,
                    question_count=generation_form.cleaned_data['question_count'],
                    source_text=source_text,
                    file_content=file_content,
                    mime_type=mime_type,
                )
                with transaction.atomic():
                    for generated_question in generated_questions:
                        question = Question.objects.create(
                            exam=exam,
                            text=generated_question.text,
                            q_type=generated_question.q_type,
                            marks=generated_question.marks,
                            source_type=generated_question.source_type,
                            in_paper=False,
                        )
                        for label, option_text in generated_question.options.items():
                            Option.objects.create(
                                question=question,
                                text=option_text,
                                is_correct=label == generated_question.correct_option,
                            )
            except QuestionImportError as exc:
                messages.error(request, str(exc))
            else:
                mcq_count = sum(
                    question.q_type == 'mcq'
                    for question in generated_questions
                )
                descriptive_count = len(generated_questions) - mcq_count
                messages.success(
                    request,
                    f'Added {len(generated_questions)} question(s) to {exam.title} '
                    f'({mcq_count} MCQ, {descriptive_count} descriptive). '
                    'Choose questions from Section A and save the final paper in Section B.',
                )
                return redirect(f'{request.path}?exam={exam.pk}')

    if request.method == 'POST':
        if request.POST.get('action') != 'save_question':
            form = QuestionForm(
                teacher=request.user,
                initial={'exam': requested_exam_id} if requested_exam_id else None,
            )
        else:
            initial = None
            if question_to_edit:
                options = list(question_to_edit.options.all().order_by('pk'))
                initial = {
                    'exam': question_to_edit.exam_id,
                    'q_type': question_to_edit.q_type,
                    'text': question_to_edit.text,
                    'marks': question_to_edit.marks,
                }
                for index, name in enumerate(('option_a', 'option_b', 'option_c', 'option_d')):
                    initial[name] = options[index].text if index < len(options) else ''
                correct_option = next(
                    (index for index, option in enumerate(options) if option.is_correct),
                    None,
                )
                if correct_option is not None:
                    initial['correct_option'] = 'ABCD'[correct_option]
            form = QuestionForm(request.POST, teacher=request.user, initial=initial)
            if form.is_valid():
                with transaction.atomic():
                    question = question_to_edit or Question()
                    is_new_question = question.pk is None
                    affected_exam_ids = {form.cleaned_data['exam'].pk}
                    if question_to_edit:
                        affected_exam_ids.add(question_to_edit.exam_id)
                    locked_exams = list(
                        Exam.objects.select_for_update().filter(
                            pk__in=affected_exam_ids,
                            teacher=request.user,
                        )
                    )
                    if len(locked_exams) != len(affected_exam_ids):
                        messages.error(request, 'One or more selected exams are no longer available.')
                        return redirect('manage_questions')
                    if ExamAttempt.objects.filter(exam_id__in=affected_exam_ids).exists():
                        messages.error(
                            request,
                            'Questions cannot be added or edited after student attempts have started.',
                        )
                        return redirect(
                            f'{request.path}?exam={form.cleaned_data["exam"].pk}'
                        )
                    unpublished_count = Exam.objects.filter(
                        pk__in=affected_exam_ids,
                        is_published=True,
                    ).update(is_published=False)
                    target_exam = form.cleaned_data['exam']
                    if is_new_question or (
                        question_to_edit
                        and question_to_edit.exam_id != target_exam.pk
                    ):
                        if question_to_edit and not question_to_edit.in_paper:
                            question.paper_order = None
                        else:
                            last_order = Question.objects.filter(
                                exam=target_exam,
                                in_paper=True,
                            ).aggregate(max_order=Max('paper_order'))['max_order']
                            question.paper_order = (last_order or 0) + 1
                    question.exam = target_exam
                    question.text = form.cleaned_data['text']
                    question.q_type = form.cleaned_data['q_type']
                    question.marks = form.cleaned_data['marks']
                    if is_new_question:
                        question.source_type = 'manual'
                        question.in_paper = True
                    question.save()
                    question.options.all().delete()
                    if question.q_type == 'mcq':
                        for letter, field_name in zip(
                            'ABCD',
                            ('option_a', 'option_b', 'option_c', 'option_d'),
                        ):
                            Option.objects.create(
                                question=question,
                                text=form.cleaned_data[field_name],
                                is_correct=letter == form.cleaned_data['correct_option'],
                            )
                if unpublished_count:
                    messages.success(
                        request,
                        'Question saved. The affected exam was unpublished; review it and publish again when it is ready.',
                    )
                else:
                    messages.success(
                        request,
                        'Question updated successfully.' if question_to_edit else 'Question added successfully.',
                    )
                return redirect(f'{request.path}?exam={form.cleaned_data["exam"].pk}')
    elif question_to_edit:
        options = list(question_to_edit.options.all().order_by('pk'))
        initial = {
            'exam': question_to_edit.exam_id,
            'q_type': question_to_edit.q_type,
            'text': question_to_edit.text,
            'marks': question_to_edit.marks,
        }
        for index, name in enumerate(('option_a', 'option_b', 'option_c', 'option_d')):
            initial[name] = options[index].text if index < len(options) else ''
        correct_option = next(
            (index for index, option in enumerate(options) if option.is_correct),
            None,
        )
        if correct_option is not None:
            initial['correct_option'] = 'ABCD'[correct_option]
        form = QuestionForm(teacher=request.user, initial=initial)
    else:
        form = QuestionForm(
            teacher=request.user,
            initial={'exam': requested_exam_id} if requested_exam_id else None,
        )

    exams = (
        Exam.objects.filter(teacher=request.user)
        .prefetch_related('questions__options')
        .order_by('-created_at')
    )
    selected_exam_id = requested_exam_id
    selected_exam = None
    if selected_exam_id:
        selected_exam = (
            Exam.objects.filter(teacher=request.user)
            .prefetch_related('questions__options')
            .filter(pk=selected_exam_id)
            .first()
        )
    for exam in exams:
        exam.paper_question_count = exam.questions.filter(in_paper=True).count()
        exam.publish_ready = is_exam_ready(exam)
    exam_ids_with_attempts = set(
        ExamAttempt.objects.filter(exam__teacher=request.user)
        .values_list('exam_id', flat=True)
        .distinct()
    )
    for exam in exams:
        exam.has_attempts = exam.pk in exam_ids_with_attempts
    generated_pool = []
    paper_questions = []
    if selected_exam:
        generated_pool = list(
            selected_exam.questions.filter(
                in_paper=False,
                source_type__in=('pdf', 'text', 'image'),
            ).prefetch_related('options').order_by('pk')
        )
        paper_questions = list(
            selected_exam.questions.filter(in_paper=True)
            .prefetch_related('options')
            .order_by('paper_order', 'pk')
        )
    paper_total_marks = sum(question.marks for question in paper_questions)
    selected_generated_count = sum(
        question.source_type != 'manual'
        for question in paper_questions
    )
    generated_question_count = len(generated_pool) + selected_generated_count
    source_groups = []
    for source_value, source_label in Question.SOURCE_TYPES:
        if source_value == 'manual':
            continue
        source_questions = [
            question
            for question in generated_pool
            if question.source_type == source_value
        ]
        if source_questions:
            source_groups.append({
                'value': source_value,
                'label': source_label,
                'questions': source_questions,
            })
    has_attempts = (
        ExamAttempt.objects.filter(exam=selected_exam).exists()
        if selected_exam
        else False
    )
    return render(request, 'exams/manage_questions.html', {
        'form': form,
        'generation_form': generation_form,
        'exams': exams,
        'selected_exam': selected_exam,
        'generated_pool': generated_pool,
        'generated_question_count': generated_question_count,
        'selected_generated_count': selected_generated_count,
        'source_groups': source_groups,
        'paper_questions': paper_questions,
        'paper_total_marks': paper_total_marks,
        'has_attempts': has_attempts,
        'editing_question': question_to_edit,
        'question_action_forms': paper_questions + generated_pool,
        'option_fields': (
            (form['option_a'], 'A'),
            (form['option_b'], 'B'),
            (form['option_c'], 'C'),
            (form['option_d'], 'D'),
        ),
        'current_page': 'manage_questions',
    })

@teacher_required
def student_results(request):
    if request.method == 'POST' and request.POST.get('action') == 'grade_attempt':
        with transaction.atomic():
            attempt = get_object_or_404(
                ExamAttempt.objects.select_for_update().filter(
                    exam__teacher=request.user,
                    is_submitted=True,
                ),
                pk=request.POST.get('attempt_id'),
            )
            if attempt.is_graded:
                messages.info(request, 'This attempt has already been fully graded.')
                return redirect('student_results')

            descriptive_questions = list(
                attempt.exam.questions.filter(
                    in_paper=True,
                    q_type='desc',
                ).order_by('paper_order', 'pk')
            )
            answers_by_question = {
                answer.question_id: answer
                for answer in attempt.answers.filter(
                    question__in=descriptive_questions,
                )
            }
            grades = []
            for question in descriptive_questions:
                answer = answers_by_question.get(question.pk)
                if answer and answer.awarded_marks is not None:
                    continue
                raw_marks = request.POST.get(f'marks_{question.pk}', '').strip()
                if not raw_marks:
                    continue
                try:
                    marks = int(raw_marks)
                except ValueError:
                    messages.error(request, 'Marks must be whole numbers.')
                    return redirect('student_results')
                if marks < 0 or marks > question.marks:
                    messages.error(
                        request,
                        f'Marks for each answer must be between 0 and {question.marks}.',
                    )
                    return redirect('student_results')
                grades.append((question, answer, marks))

            if not grades:
                messages.error(request, 'Enter marks for at least one descriptive answer.')
                return redirect('student_results')

            for question, answer, marks in grades:
                if answer:
                    answer.awarded_marks = marks
                    answer.save(update_fields=('awarded_marks',))
                else:
                    StudentAnswer.objects.create(
                        attempt=attempt,
                        question=question,
                        awarded_marks=marks,
                    )

            attempt.refresh_from_db()
            answered_question_ids = set(
                attempt.answers.filter(
                    question__q_type='desc',
                    awarded_marks__isnull=False,
                ).values_list('question_id', flat=True)
            )
            remaining_answers = any(
                question.pk not in answered_question_ids
                for question in descriptive_questions
            )
            attempt.score = sum(
                answer.awarded_marks or 0
                for answer in attempt.answers.all()
            )
            attempt.is_graded = not remaining_answers
            attempt.save(update_fields=('score', 'is_graded'))

        if attempt.is_graded:
            messages.success(
                request,
                f'All descriptive answers for {attempt.student.username} were graded.',
            )
        else:
            messages.success(
                request,
                f'Saved marks for {len(grades)} answer(s). The attempt is still awaiting review.',
            )
        return redirect('student_results')

    exams = Exam.objects.filter(teacher=request.user).order_by('title')
    selected_exam_id = request.GET.get('exam', '')
    attempts_query = ExamAttempt.objects.filter(exam__teacher=request.user)
    if selected_exam_id:
        attempts_query = attempts_query.filter(exam_id=selected_exam_id)
    attempts = list(
        attempts_query
        .select_related('student', 'exam')
        .prefetch_related('answers__question', 'answers__selected_option')
        .order_by('-started_at', '-attempt_number')
    )
    for attempt in attempts:
        attempt.duration_seconds = max(
            0,
            int(
                (
                    (attempt.submitted_at or timezone.now())
                    - attempt.started_at
                ).total_seconds()
            ),
        )
        attempt.duration_display = (
            f'{attempt.duration_seconds // 60}m {attempt.duration_seconds % 60:02d}s'
        )
        if not attempt.is_submitted:
            attempt.result_status = 'In progress'
        elif not attempt.is_graded:
            attempt.result_status = 'Awaiting review'
        elif attempt.score >= attempt.exam.passing_marks:
            attempt.result_status = 'Passed'
        else:
            attempt.result_status = 'Failed'

        answer_by_question = {answer.question_id: answer for answer in attempt.answers.all()}
        attempt.question_details = []
        for question in attempt.exam.questions.filter(in_paper=True).order_by(
            'paper_order',
            'pk',
        ):
            answer = answer_by_question.get(question.pk)
            correct_option = question.options.filter(is_correct=True).first()
            attempt.question_details.append({
                'question': question,
                'answer': answer,
                'student_answer': (
                    answer.selected_option.text
                    if answer and answer.selected_option_id
                    else answer.descriptive_text
                    if answer and answer.descriptive_text
                    else 'Not answered'
                ),
                'correct_answer': (
                    answer.correct_answer_text
                    if answer and answer.correct_answer_text
                    else correct_option.text
                    if question.q_type == 'mcq' and correct_option
                    else ''
                ),
                'awarded_marks': answer.awarded_marks if answer else None,
                'is_correct': answer.is_correct if answer else None,
                'needs_review': bool(
                    attempt.is_submitted
                    and question.q_type == 'desc'
                    and (not answer or answer.awarded_marks is None)
                ),
            })

    graded_submissions = [
        attempt for attempt in attempts if attempt.is_submitted and attempt.is_graded
    ]
    average_score = (
        round(
            sum(
                attempt.score * 100 / attempt.exam.total_marks
                for attempt in graded_submissions
                if attempt.exam.total_marks > 0
            )
            / max(
                1,
                sum(attempt.exam.total_marks > 0 for attempt in graded_submissions),
            )
        )
        if graded_submissions
        else 0
    )
    return render(request, 'exams/student_results.html', {
        'exams': exams,
        'total_attempts': len(attempts),
        'total_submissions': sum(attempt.is_submitted for attempt in attempts),
        'average_score': average_score,
        'passed_count': sum(attempt.result_status == 'Passed' for attempt in attempts),
        'failed_count': sum(attempt.result_status == 'Failed' for attempt in attempts),
        'pending_count': sum(attempt.result_status == 'Awaiting review' for attempt in attempts),
        'in_progress_count': sum(attempt.result_status == 'In progress' for attempt in attempts),
        'attempts': attempts,
        'selected_exam_id': selected_exam_id,
        'selected_status': request.GET.get('status', '').lower(),
        'current_page': 'student_results',
    })
