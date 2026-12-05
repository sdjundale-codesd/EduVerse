from datetime import timedelta
from io import BytesIO
import json
from unittest.mock import MagicMock
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from testing.models import ExamAttempt, StudentAnswer

from .models import Exam, Option, Question
from .smart_generation import (
    QuestionImportError,
    generate_questions,
    read_uploaded_file,
)


MCQ_IMPORT_TEXT = 'Which planet is known as the Red Planet?'

MCQ_JSON = json.dumps([
    {
        'text': 'Which planet is known as the Red Planet?',
        'q_type': 'mcq',
        'options': ['Mars', 'Venus', 'Jupiter', 'Saturn'],
        'correct_index': 0,
    },
])


class TeacherExamWorkflowTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.teacher = user_model.objects.create_user(
            username='teacher',
            password='test-password-123',
            role='teacher',
        )
        self.other_teacher = user_model.objects.create_user(
            username='other-teacher',
            password='test-password-123',
            role='teacher',
        )
        self.client.force_login(self.teacher)

    def test_create_exam_persists_exam_metadata(self):
        response = self.client.post(reverse('create_exam'), {
            'title': 'Python Mid-Term',
            'subject': 'Computer Science',
            'target_class': 'BCA Year 3',
            'exam_type': 'mcq',
            'delivery_mode': 'recorded',
            'total_marks': 50,
            'passing_marks': 20,
            'duration': 45,
            'instructions': 'Answer every question.',
        })

        exam = Exam.objects.get(title='Python Mid-Term')
        self.assertRedirects(
            response,
            f'{reverse("manage_questions")}?exam={exam.pk}',
        )
        self.assertEqual(exam.teacher, self.teacher)
        self.assertFalse(exam.is_published)
        self.assertEqual(exam.subject, 'Computer Science')
        self.assertEqual(exam.target_class, 'BCA Year 3')
        self.assertEqual(exam.passing_marks, 20)
        self.assertEqual(exam.duration_minutes, 45)
        self.assertEqual(exam.instructions, 'Answer every question.')

    def test_exam_rejects_passing_marks_above_total(self):
        response = self.client.post(reverse('create_exam'), {
            'title': 'Invalid Exam',
            'subject': 'Computer Science',
            'exam_type': 'mcq',
            'delivery_mode': 'recorded',
            'total_marks': 20,
            'passing_marks': 21,
            'duration': 30,
            'instructions': '',
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Exam.objects.filter(title='Invalid Exam').exists())
        self.assertContains(response, 'Passing marks cannot exceed total marks.')

    def test_live_exam_is_limited_to_one_attempt(self):
        response = self.client.post(reverse('create_exam'), {
            'title': 'Live Quiz',
            'subject': 'Computer Science',
            'exam_type': 'mcq',
            'delivery_mode': 'live',
            'max_attempts': 5,
            'total_marks': 10,
            'passing_marks': 5,
            'duration': 15,
            'scheduled_start': (
                timezone.localtime(timezone.now() + timedelta(days=1))
                .replace(second=0, microsecond=0)
                .strftime('%Y-%m-%dT%H:%M')
            ),
            'instructions': '',
        })

        exam = Exam.objects.get(title='Live Quiz')
        self.assertRedirects(
            response,
            f'{reverse("manage_questions")}?exam={exam.pk}',
        )
        self.assertEqual(exam.delivery_mode, 'live')
        self.assertEqual(exam.max_attempts, 1)
        self.assertIsNotNone(exam.scheduled_start)

    def test_live_exam_requires_a_scheduled_start_time(self):
        response = self.client.post(reverse('create_exam'), {
            'title': 'Unscheduled live exam',
            'subject': 'Computer Science',
            'exam_type': 'mcq',
            'delivery_mode': 'live',
            'total_marks': 10,
            'passing_marks': 5,
            'duration': 15,
            'instructions': '',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Set a start date and time for a live timed exam.')
        self.assertFalse(Exam.objects.filter(title='Unscheduled live exam').exists())

    def test_live_schedule_is_saved_and_displayed_in_india_time(self):
        response = self.client.post(reverse('create_exam'), {
            'title': 'IST scheduled exam',
            'subject': 'Computer Science',
            'exam_type': 'desc',
            'delivery_mode': 'live',
            'max_attempts': 1,
            'total_marks': 10,
            'passing_marks': 5,
            'duration': 15,
            'scheduled_start': '2026-11-03T15:20',
            'instructions': '',
        })

        exam = Exam.objects.get(title='IST scheduled exam')
        self.assertRedirects(
            response,
            f'{reverse("manage_questions")}?exam={exam.pk}',
        )
        self.assertEqual(
            timezone.localtime(exam.scheduled_start).strftime('%Y-%m-%d %H:%M %Z'),
            '2026-11-03 15:20 IST',
        )
        page = self.client.get(reverse('exam_list'))
        self.assertContains(page, 'Nov 3, 2026')
        self.assertContains(page, '3:20 PM IST')

    def test_manage_exams_displays_cards_and_opens_selected_paper(self):
        exam = Exam.objects.create(
            teacher=self.teacher,
            title='Timed BCA assessment',
            subject='Computer Science',
            target_class='BCA Year 3',
            delivery_mode='live',
            scheduled_start=timezone.now() + timedelta(days=1),
            total_marks=1,
        )
        question = Question.objects.create(
            exam=exam,
            text='Describe an algorithm.',
            q_type='desc',
        )
        Exam.objects.create(
            teacher=self.teacher,
            title='Recorded practice',
            delivery_mode='recorded',
        )

        page = self.client.get(reverse('exam_list'))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'exam-management-grid')
        self.assertContains(page, 'Timed BCA assessment')
        self.assertContains(page, 'BCA Year 3')
        self.assertContains(page, 'Live exam')
        self.assertContains(page, 'Practice')
        self.assertContains(page, 'Publish')
        self.assertContains(page, 'name="action" value="toggle_exam_publication"')
        self.assertContains(page, reverse('manage_questions') + f'?exam={exam.pk}')
        self.assertContains(page, f'?edit={exam.pk}')
        self.assertContains(page, 'IST')

        details = self.client.get(
            reverse('manage_questions'),
            {'exam': exam.pk},
        )
        self.assertContains(details, 'Delete Exam')
        self.assertContains(details, 'Exam settings')
        self.assertContains(details, f'id="deleteQuestionForm-{question.pk}"')
        self.assertContains(details, f'href="{reverse("manage_questions")}?edit={question.pk}&amp;exam={exam.pk}"')
        self.assertContains(details, f'form="deleteQuestionForm-{question.pk}"')

    def test_teacher_can_edit_exam_settings_before_attempts(self):
        exam = Exam.objects.create(
            teacher=self.teacher,
            title='Draft exam',
            target_class='BCA Year 2',
        )
        scheduled_start = (
            timezone.localtime(timezone.now() + timedelta(days=2))
            .replace(second=0, microsecond=0)
        )
        response = self.client.post(reverse('create_exam'), {
            'action': 'save_exam',
            'exam_id': exam.pk,
            'title': 'Updated exam',
            'subject': 'Mathematics',
            'target_class': 'BCA Year 3',
            'exam_type': 'mcq',
            'delivery_mode': 'live',
            'scheduled_start': scheduled_start.strftime('%Y-%m-%dT%H:%M'),
            'max_attempts': 1,
            'total_marks': 20,
            'passing_marks': 10,
            'duration': 30,
            'instructions': 'Read each question carefully.',
        }, follow=True)

        exam.refresh_from_db()
        self.assertContains(response, '&quot;Updated exam&quot; settings were updated.')
        self.assertEqual(exam.title, 'Updated exam')
        self.assertEqual(exam.target_class, 'BCA Year 3')
        self.assertEqual(exam.delivery_mode, 'live')
        self.assertEqual(exam.max_attempts, 1)
        self.assertIsNotNone(exam.scheduled_start)

    def test_teacher_can_delete_exam_without_attempts_and_cannot_delete_with_attempts(self):
        deletable = Exam.objects.create(teacher=self.teacher, title='Disposable exam')
        question = Question.objects.create(
            exam=deletable,
            text='Deleted with its exam',
            q_type='desc',
        )
        deleted = self.client.post(reverse('create_exam'), {
            'action': 'delete_exam',
            'exam_id': deletable.pk,
        }, follow=True)
        self.assertContains(deleted, '&quot;Disposable exam&quot; and its questions were deleted.')
        self.assertFalse(Exam.objects.filter(pk=deletable.pk).exists())
        self.assertFalse(Question.objects.filter(pk=question.pk).exists())

        protected = Exam.objects.create(teacher=self.teacher, title='Attempted exam')
        student = get_user_model().objects.create_user(
            username='delete-protection-student',
            password='test-password-123',
            role='student',
        )
        ExamAttempt.objects.create(student=student, exam=protected)
        blocked = self.client.post(reverse('create_exam'), {
            'action': 'delete_exam',
            'exam_id': protected.pk,
        }, follow=True)
        self.assertContains(blocked, 'This exam cannot be deleted because student attempts already exist.')
        self.assertTrue(Exam.objects.filter(pk=protected.pk).exists())

        foreign_exam = Exam.objects.create(
            teacher=self.other_teacher,
            title='Another teacher exam',
        )
        forbidden = self.client.post(reverse('create_exam'), {
            'action': 'delete_exam',
            'exam_id': foreign_exam.pk,
        })
        self.assertEqual(forbidden.status_code, 404)
        self.assertTrue(Exam.objects.filter(pk=foreign_exam.pk).exists())

    def test_recorded_exam_can_have_unlimited_attempts(self):
        response = self.client.post(reverse('create_exam'), {
            'title': 'Practice Quiz',
            'subject': 'Computer Science',
            'exam_type': 'mcq',
            'delivery_mode': 'recorded',
            'max_attempts': '',
            'total_marks': 10,
            'passing_marks': 5,
            'duration': 15,
            'instructions': '',
        })

        exam = Exam.objects.get(title='Practice Quiz')
        self.assertRedirects(
            response,
            f'{reverse("manage_questions")}?exam={exam.pk}',
        )
        self.assertIsNone(exam.max_attempts)

    def test_teacher_can_publish_ready_exam_and_unpublish_it(self):
        exam = Exam.objects.create(
            teacher=self.teacher,
            title='Ready exam',
            total_marks=1,
        )
        question = Question.objects.create(
            exam=exam,
            text='What is 2 + 2?',
            q_type='mcq',
        )
        for letter in ('A', 'B', 'C', 'D'):
            Option.objects.create(
                question=question,
                text=letter,
                is_correct=letter == 'B',
            )

        manage_page = self.client.get(reverse('exam_list'))
        self.assertContains(manage_page, 'Publish')
        self.assertContains(manage_page, 'name="action" value="toggle_exam_publication"')
        self.assertEqual(
            manage_page.request['PATH_INFO'],
            reverse('exam_list'),
        )

        design_page = self.client.get(reverse('manage_questions'), {'exam': exam.pk})
        self.assertNotContains(design_page, 'Publish exam')
        self.assertNotContains(design_page, 'Publish to all students')

        published = self.client.post(reverse('exam_list'), {
            'action': 'toggle_exam_publication',
            'exam_id': exam.pk,
        }, follow=True)

        exam.refresh_from_db()
        self.assertTrue(exam.is_published)
        self.assertContains(published, 'is now published for all students.')
        self.assertContains(published, 'Unpublish')

        unpublished = self.client.post(reverse('exam_list'), {
            'action': 'toggle_exam_publication',
            'exam_id': exam.pk,
        }, follow=True)

        exam.refresh_from_db()
        self.assertFalse(exam.is_published)
        self.assertContains(unpublished, 'is now unpublished and hidden from students.')

    def test_teacher_cannot_publish_exam_without_questions(self):
        exam = Exam.objects.create(teacher=self.teacher, title='Incomplete exam')
        manage_page = self.client.get(reverse('exam_list'))
        self.assertContains(manage_page, 'Publish')
        self.assertContains(manage_page, 'Add valid questions and check marks before publishing')

        response = self.client.post(reverse('exam_list'), {
            'action': 'toggle_exam_publication',
            'exam_id': exam.pk,
        }, follow=True)

        exam.refresh_from_db()
        self.assertFalse(exam.is_published)
        self.assertContains(response, 'cannot be published yet')

    def test_teacher_cannot_publish_another_teachers_exam(self):
        exam = Exam.objects.create(teacher=self.other_teacher, title='Other exam')

        response = self.client.post(reverse('exam_list'), {
            'action': 'toggle_exam_publication',
            'exam_id': exam.pk,
        })

        self.assertEqual(response.status_code, 404)
        exam.refresh_from_db()
        self.assertFalse(exam.is_published)

    def test_design_test_paper_shows_manual_form_and_smart_generation(self):
        exam = Exam.objects.create(teacher=self.teacher, title='Design test')
        Question.objects.create(
            exam=exam,
            text='Existing question stays in the database.',
            q_type='desc',
        )

        response = self.client.get(
            reverse('manage_questions'),
            {'exam': exam.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Design Question &amp; Test Paper')
        self.assertContains(response, 'name="action" value="save_question"')
        self.assertContains(response, 'name="action" value="generate_questions"')
        self.assertContains(response, 'id="questionForm"')
        self.assertContains(response, 'Smart test paper generation')
        self.assertContains(response, 'Generate from PDF')
        self.assertContains(response, 'Generate from text')
        self.assertContains(response, 'Generate from image')
        self.assertContains(response, 'generationSourceFile')
        self.assertContains(response, 'Arrange paper questions')
        self.assertContains(response, 'Manual question addition')
        self.assertNotContains(response, 'Publish exam')
        self.assertNotContains(response, 'Publish to all students')
        self.assertContains(response, 'No generated questions for this exam yet')
        self.assertContains(response, 'Manual questions are added directly to section B')
        self.assertContains(response, 'data-paper-add-all')
        self.assertContains(response, 'id="paperSaveStatus"')
        self.assertNotContains(response, 'Question bank')
        self.assertNotContains(response, 'questionRows')
        self.assertContains(response, 'Existing question stays in the database.')
        self.assertTrue(Question.objects.filter(exam=exam).exists())
        page = response.content.decode()
        self.assertLess(page.index('Smart test paper generation'), page.index('Manual question addition'))

    def test_manage_questions_without_exam_selects_latest_exam_and_loads_workspace(self):
        older_exam = Exam.objects.create(teacher=self.teacher, title='Older exam')
        latest_exam = Exam.objects.create(teacher=self.teacher, title='Latest exam')
        Question.objects.create(
            exam=latest_exam,
            text='Latest exam manual question',
            q_type='desc',
        )

        response = self.client.get(reverse('manage_questions'), follow=True)

        self.assertRedirects(
            response,
            f'{reverse("manage_questions")}?exam={latest_exam.pk}',
        )
        self.assertEqual(response.context['selected_exam'], latest_exam)
        self.assertContains(response, 'id="generatedQuestionPool"')
        self.assertContains(response, 'id="finalQuestionPaper"')
        self.assertContains(response, 'Latest exam manual question')
        self.assertEqual(
            response.context['generation_form']['exam'].value(),
            str(latest_exam.pk),
        )
        self.assertNotEqual(response.context['selected_exam'], older_exam)

    def test_generated_paper_questions_have_checkbox_selection_controls(self):
        exam = Exam.objects.create(teacher=self.teacher, title='Checkbox paper')
        Question.objects.create(
            exam=exam,
            text='Generated source question',
            q_type='desc',
            source_type='text',
            in_paper=False,
        )

        response = self.client.get(
            reverse('manage_questions'),
            {'exam': exam.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-paper-select')
        self.assertContains(response, 'aria-label="Add question to final paper"')
        self.assertRegex(
            response.content.decode(),
            r'data-paper-action="up"\s+aria-label="Move question up"\s+hidden',
        )
        self.assertContains(response, 'Tick a question in A to add it to B.')
        self.assertContains(response, 'Paper is saved. Make changes to enable Save Paper.')
        self.assertEqual(len(response.context['generated_pool']), 1)
        self.assertEqual(response.context['generated_question_count'], 1)
        self.assertEqual(response.context['selected_generated_count'], 0)

    @override_settings(GEMINI_API_KEY='test-key')
    def test_gemini_text_generation_returns_structured_questions(self):
        response = MagicMock()
        response.text = MCQ_JSON
        client = MagicMock()
        client.models.generate_content.return_value = response

        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test-key'}), patch(
            'exams.smart_generation.genai.Client', return_value=client,
        ):
            parsed = generate_questions(
                exam_type='mcq',
                source_type='text',
                question_count=1,
                source_text='Solar system lesson',
            )

        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0].q_type, 'mcq')
        self.assertEqual(parsed[0].options['A'], 'Mars')
        self.assertEqual(parsed[0].correct_option, 'A')

    def test_gemini_timeout_returns_user_friendly_error(self):
        client = MagicMock()
        client.models.generate_content.side_effect = Exception('Request timed out')

        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test-key'}), patch(
            'exams.smart_generation.genai.Client', return_value=client,
        ), self.assertRaisesMessage(QuestionImportError, 'took too long'):
            generate_questions(
                exam_type='mcq',
                source_type='text',
                question_count=1,
                source_text='Solar system lesson',
            )

    def test_gemini_rejects_invalid_json(self):
        response = MagicMock()
        response.text = 'not valid json'
        client = MagicMock()
        client.models.generate_content.return_value = response

        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test-key'}), patch(
            'exams.smart_generation.genai.Client', return_value=client,
        ), self.assertRaisesMessage(QuestionImportError, 'invalid question data'):
            generate_questions(
                exam_type='mcq',
                source_type='text',
                question_count=1,
                source_text='Solar system lesson',
            )

    def test_gemini_rejects_a_different_question_count(self):
        response = MagicMock()
        response.text = json.dumps([
            {
                'text': 'First question',
                'q_type': 'desc',
                'options': [],
                'correct_index': None,
            },
            {
                'text': 'Second question',
                'q_type': 'desc',
                'options': [],
                'correct_index': None,
            },
        ])
        client = MagicMock()
        client.models.generate_content.return_value = response

        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test-key'}), patch(
            'exams.smart_generation.genai.Client', return_value=client,
        ), self.assertRaisesMessage(
            QuestionImportError,
            'different number of questions than requested',
        ):
            generate_questions(
                exam_type='desc',
                source_type='text',
                question_count=1,
                source_text='Solar system lesson',
            )

    def test_gemini_fallback_retries_unavailable_primary_model(self):
        response = MagicMock()
        response.text = MCQ_JSON
        client = MagicMock()
        client.models.generate_content.side_effect = [
            Exception('503 Service Unavailable'),
            response,
        ]

        with patch.dict('os.environ', {
            'GEMINI_API_KEY': 'test-key',
            'GEMINI_MODEL': 'primary-model',
            'GEMINI_FALLBACK_MODEL': 'fallback-model',
        }), patch('exams.smart_generation.genai.Client', return_value=client):
            parsed = generate_questions(
                exam_type='mcq',
                source_type='text',
                question_count=1,
                source_text='Solar system lesson',
            )

        self.assertEqual(parsed[0].correct_option, 'A')
        self.assertEqual(client.models.generate_content.call_count, 2)

    def test_smart_generation_keeps_questions_in_source_pool_until_selected(self):
        exam = Exam.objects.create(
            teacher=self.teacher,
            title='Published practice',
            is_published=True,
        )
        manual_question = Question.objects.create(
            exam=exam,
            text='Manual question',
            q_type='mcq',
        )
        for letter in 'ABCD':
            Option.objects.create(
                question=manual_question,
                text=f'Option {letter}',
                is_correct=letter == 'A',
            )

        gemini_response = MagicMock()
        gemini_response.text = MCQ_JSON
        client = MagicMock()
        client.models.generate_content.return_value = gemini_response
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test-key'}), patch(
            'exams.smart_generation.genai.Client', return_value=client,
        ):
            response = self.client.post(reverse('manage_questions'), {
                'action': 'generate_questions',
                'exam': exam.pk,
                'source_type': 'text',
                'source_text': MCQ_IMPORT_TEXT,
                'question_count': 1,
            }, follow=True)

        self.assertRedirects(
            response,
            f'{reverse("manage_questions")}?exam={exam.pk}',
        )
        self.assertContains(
            response,
            'Choose questions from Section A and save the final paper in Section B.',
        )
        exam.refresh_from_db()
        self.assertTrue(exam.is_published)
        question = Question.objects.get(exam=exam, source_type='text')
        self.assertEqual(question.text, 'Which planet is known as the Red Planet?')
        self.assertEqual(question.q_type, 'mcq')
        self.assertFalse(question.in_paper)
        self.assertIn(question, response.context['generated_pool'])
        self.assertNotIn(question, response.context['paper_questions'])
        self.assertEqual(question.options.count(), 4)
        self.assertEqual(
            question.options.get(is_correct=True).text,
            'Mars',
        )
        self.assertContains(
            response,
            'Added 1 question(s) to Published practice (1 MCQ, 0 descriptive).',
        )

    def test_clear_generated_pool_keeps_final_paper_and_manual_questions(self):
        exam = Exam.objects.create(teacher=self.teacher, title='Clear source pool')
        generated_in_pool = Question.objects.create(
            exam=exam,
            text='Unused generated question',
            q_type='desc',
            source_type='pdf',
            in_paper=False,
        )
        generated_in_paper = Question.objects.create(
            exam=exam,
            text='Selected generated question',
            q_type='desc',
            source_type='text',
            in_paper=True,
            paper_order=1,
        )
        manual_question = Question.objects.create(
            exam=exam,
            text='Manual paper question',
            q_type='desc',
            source_type='manual',
            in_paper=True,
            paper_order=2,
        )

        page = self.client.get(reverse('manage_questions'), {'exam': exam.pk})
        self.assertContains(page, 'Clear parsed questions')
        self.assertContains(page, 'id="clearGeneratedPoolForm"')
        self.assertContains(page, 'Generated questions start in Section A.')

        response = self.client.post(reverse('manage_questions'), {
            'action': 'clear_generated_pool',
            'exam_id': exam.pk,
        }, follow=True)

        self.assertRedirects(
            response,
            f'{reverse("manage_questions")}?exam={exam.pk}',
        )
        self.assertContains(response, 'Cleared 1 generated question(s) from Section A.')
        self.assertContains(response, 'All generated questions are already in the paper')
        self.assertFalse(Question.objects.filter(pk=generated_in_pool.pk).exists())
        self.assertTrue(Question.objects.filter(pk=generated_in_paper.pk).exists())
        self.assertTrue(Question.objects.filter(pk=manual_question.pk).exists())
        self.assertEqual(len(response.context['generated_pool']), 0)
        self.assertEqual(len(response.context['paper_questions']), 2)

    def test_clear_generated_pool_is_locked_after_student_attempts_start(self):
        exam = Exam.objects.create(teacher=self.teacher, title='Started source pool')
        generated_question = Question.objects.create(
            exam=exam,
            text='Generated question',
            q_type='desc',
            source_type='pdf',
            in_paper=False,
        )
        student = get_user_model().objects.create_user(
            username='clear-pool-lock-student',
            password='test-password-123',
            role='student',
        )
        ExamAttempt.objects.create(student=student, exam=exam)

        page = self.client.get(reverse('manage_questions'), {'exam': exam.pk})
        self.assertTrue(page.context['has_attempts'])
        self.assertRegex(
            page.content.decode(),
            r'<button[^>]*form="clearGeneratedPoolForm"[^>]*disabled',
        )

        response = self.client.post(reverse('manage_questions'), {
            'action': 'clear_generated_pool',
            'exam_id': exam.pk,
        }, follow=True)

        self.assertContains(
            response,
            'Generated questions cannot be cleared after student attempts have started.',
        )
        self.assertTrue(Question.objects.filter(pk=generated_question.pk).exists())

    def test_paper_workspace_saves_generated_question_selection_and_order(self):
        exam = Exam.objects.create(
            teacher=self.teacher,
            title='Science paper',
            exam_type='mcq',
        )
        manual_question = Question.objects.create(
            exam=exam,
            text='Manual question',
            q_type='mcq',
            source_type='manual',
            in_paper=True,
        )
        generated_question = Question.objects.create(
            exam=exam,
            text='Generated question',
            q_type='mcq',
            source_type='pdf',
            in_paper=False,
        )
        for question in (manual_question, generated_question):
            for letter in 'ABCD':
                Option.objects.create(
                    question=question,
                    text=f'{question.text} option {letter}',
                    is_correct=letter == 'A',
                )

        page = self.client.get(f'{reverse("manage_questions")}?exam={exam.pk}')
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, 'A · Generated Questions')
        self.assertContains(page, 'B · Final Question Paper')
        self.assertContains(page, 'Generated question')
        self.assertContains(page, 'Manual question')
        self.assertContains(page, 'PDF')

        response = self.client.post(
            reverse('manage_questions'),
            {
                'action': 'save_paper_order',
                'exam_id': exam.pk,
                'question_ids': [generated_question.pk, manual_question.pk],
            },
            follow=True,
        )

        self.assertRedirects(
            response,
            f'{reverse("manage_questions")}?exam={exam.pk}',
        )
        generated_question.refresh_from_db()
        manual_question.refresh_from_db()
        self.assertTrue(generated_question.in_paper)
        self.assertEqual(generated_question.paper_order, 1)
        self.assertTrue(manual_question.in_paper)
        self.assertEqual(manual_question.paper_order, 2)

    def test_paper_workspace_cannot_remove_manual_questions_or_foreign_questions(self):
        exam = Exam.objects.create(teacher=self.teacher, title='Science paper')
        manual_question = Question.objects.create(
            exam=exam,
            text='Manual question',
            q_type='desc',
        )
        response = self.client.post(reverse('manage_questions'), {
            'action': 'save_paper_order',
            'exam_id': exam.pk,
            'question_ids': [],
        }, follow=True)
        self.assertContains(response, 'Add at least one question')
        manual_question.refresh_from_db()
        self.assertTrue(manual_question.in_paper)

        foreign_exam = Exam.objects.create(
            teacher=self.other_teacher,
            title='Other teacher paper',
        )
        foreign_question = Question.objects.create(
            exam=foreign_exam,
            text='Foreign question',
            q_type='desc',
        )
        response = self.client.post(reverse('manage_questions'), {
            'action': 'save_paper_order',
            'exam_id': exam.pk,
            'question_ids': [foreign_question.pk],
        }, follow=True)
        self.assertContains(response, 'do not belong to this exam')
        foreign_question.refresh_from_db()
        self.assertTrue(foreign_question.in_paper)

        response = self.client.post(reverse('manage_questions'), {
            'action': 'save_paper_order',
            'exam_id': exam.pk,
            'question_ids': [],
        })
        self.assertEqual(response.status_code, 302)

    def test_paper_order_cannot_omit_existing_manual_questions(self):
        exam = Exam.objects.create(teacher=self.teacher, title='Mixed paper')
        manual_question = Question.objects.create(
            exam=exam,
            text='Manual question',
            q_type='desc',
        )
        generated_question = Question.objects.create(
            exam=exam,
            text='Imported question',
            q_type='desc',
            source_type='text',
            in_paper=False,
        )

        response = self.client.post(reverse('manage_questions'), {
            'action': 'save_paper_order',
            'exam_id': exam.pk,
            'question_ids': [generated_question.pk],
        }, follow=True)

        self.assertContains(response, 'Keep the manual questions in the final paper')
        manual_question.refresh_from_db()
        generated_question.refresh_from_db()
        self.assertTrue(manual_question.in_paper)
        self.assertFalse(generated_question.in_paper)

    def test_paper_order_is_locked_after_a_student_attempt_exists(self):
        exam = Exam.objects.create(teacher=self.teacher, title='Started paper')
        question = Question.objects.create(
            exam=exam,
            text='Manual question',
            q_type='desc',
        )
        student = get_user_model().objects.create_user(
            username='paper-lock-student',
            password='test-password-123',
            role='student',
        )
        ExamAttempt.objects.create(student=student, exam=exam)

        response = self.client.post(reverse('manage_questions'), {
            'action': 'save_paper_order',
            'exam_id': exam.pk,
            'question_ids': [question.pk],
        }, follow=True)

        self.assertContains(
            response,
            'This paper cannot be rearranged after student attempts have started.',
        )
        question.refresh_from_db()
        self.assertTrue(question.in_paper)
        self.assertIsNone(question.paper_order)

    def test_smart_generation_processes_pdf_and_image_uploads(self):
        pdf_exam = Exam.objects.create(teacher=self.teacher, title='PDF import')
        pdf_upload = SimpleUploadedFile(
            'questions.pdf',
            b'%PDF-1.4 test',
            content_type='application/pdf',
        )
        response = MagicMock()
        response.text = MCQ_JSON
        client = MagicMock()
        client.models.generate_content.return_value = response
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test-key'}), patch(
            'exams.smart_generation.genai.Client', return_value=client,
        ):
            pdf_response = self.client.post(reverse('manage_questions'), {
                'action': 'generate_questions',
                'exam': pdf_exam.pk,
                'source_type': 'pdf',
                'source_file': pdf_upload,
                'question_count': 1,
            })

        self.assertRedirects(
            pdf_response,
            f'{reverse("manage_questions")}?exam={pdf_exam.pk}',
        )
        self.assertEqual(Question.objects.filter(exam=pdf_exam).count(), 1)

        image_exam = Exam.objects.create(teacher=self.teacher, title='Image import')
        image_upload = SimpleUploadedFile(
            'questions.png',
            b'image bytes',
            content_type='image/png',
        )
        response = MagicMock()
        response.text = MCQ_JSON
        client = MagicMock()
        client.models.generate_content.return_value = response
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test-key'}), patch(
            'exams.smart_generation.genai.Client', return_value=client,
        ):
            image_response = self.client.post(reverse('manage_questions'), {
                'action': 'generate_questions',
                'exam': image_exam.pk,
                'source_type': 'image',
                'source_file': image_upload,
                'question_count': 1,
            })

        self.assertRedirects(
            image_response,
            f'{reverse("manage_questions")}?exam={image_exam.pk}',
        )
        self.assertEqual(Question.objects.filter(exam=image_exam).count(), 1)

    def test_smart_generation_rejects_foreign_exam_and_invalid_text(self):
        foreign_exam = Exam.objects.create(
            teacher=self.other_teacher,
            title='Other teacher exam',
        )
        response = self.client.post(reverse('manage_questions'), {
            'action': 'generate_questions',
            'exam': foreign_exam.pk,
            'source_type': 'text',
            'source_text': MCQ_IMPORT_TEXT,
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Question.objects.filter(exam=foreign_exam).exists())
        self.assertContains(response, 'Select a valid choice')

        own_exam = Exam.objects.create(teacher=self.teacher, title='Own exam')
        response = MagicMock()
        response.text = 'not valid json'
        client = MagicMock()
        client.models.generate_content.return_value = response
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test-key'}), patch(
            'exams.smart_generation.genai.Client', return_value=client,
        ):
            response = self.client.post(reverse('manage_questions'), {
                'action': 'generate_questions',
                'exam': own_exam.pk,
                'source_type': 'text',
                'source_text': 'Solar system lesson.',
                'question_count': 1,
            })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Question.objects.filter(exam=own_exam).exists())
        self.assertContains(response, 'invalid question data')

    def test_smart_generation_rejects_questions_incompatible_with_exam_type(self):
        exam = Exam.objects.create(
            teacher=self.teacher,
            title='Descriptive exam',
            exam_type='desc',
        )
        gemini_response = MagicMock()
        gemini_response.text = MCQ_JSON
        client = MagicMock()
        client.models.generate_content.return_value = gemini_response
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test-key'}), patch(
            'exams.smart_generation.genai.Client', return_value=client,
        ):
            response = self.client.post(reverse('manage_questions'), {
                'action': 'generate_questions',
                'exam': exam.pk,
                'source_type': 'text',
                'source_text': MCQ_IMPORT_TEXT,
                'question_count': 1,
            })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Question.objects.filter(exam=exam).exists())
        self.assertContains(response, 'Gemini returned a question not allowed for this descriptive exam')

    def test_uploaded_files_are_closed_after_reading(self):
        uploaded_file = SimpleUploadedFile('questions.pdf', b'%PDF-1.4')

        self.assertEqual(read_uploaded_file(uploaded_file), b'%PDF-1.4')
        self.assertTrue(uploaded_file.closed)

    def test_gemini_image_generation_sends_image_bytes(self):
        response = MagicMock()
        response.text = MCQ_JSON
        client = MagicMock()
        client.models.generate_content.return_value = response

        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test-key'}), patch(
            'exams.smart_generation.genai.Client', return_value=client,
        ):
            parsed = generate_questions(
                exam_type='mcq',
                source_type='image',
                question_count=1,
                file_content=b'image bytes',
                mime_type='image/png',
            )

        self.assertEqual(parsed[0].text, 'Which planet is known as the Red Planet?')

    def test_gemini_pdf_generation_sends_pdf_bytes(self):
        response = MagicMock()
        response.text = MCQ_JSON
        client = MagicMock()
        client.models.generate_content.return_value = response

        with patch.dict('os.environ', {'GEMINI_API_KEY': 'test-key'}), patch(
            'exams.smart_generation.genai.Client', return_value=client,
        ):
            parsed = generate_questions(
                exam_type='mcq',
                source_type='pdf',
                question_count=1,
                file_content=b'%PDF-1.4 test',
                mime_type='application/pdf',
            )

        self.assertEqual(parsed[0].correct_option, 'A')

    def test_question_create_edit_delete_and_teacher_scope(self):
        exam = Exam.objects.create(
            teacher=self.teacher,
            title='Algebra',
        )
        response = self.client.post(reverse('manage_questions'), {
            'action': 'save_question',
            'exam': exam.pk,
            'q_type': 'mcq',
            'text': 'What is 2 + 2?',
            'option_a': '3',
            'option_b': '4',
            'option_c': '5',
            'option_d': '6',
            'correct_option': 'B',
            'marks': 2,
        })

        self.assertRedirects(
            response,
            f'{reverse("manage_questions")}?exam={exam.pk}',
        )
        question = Question.objects.get(exam=exam)
        self.assertEqual(question.options.filter(is_correct=True).get().text, '4')
        self.assertEqual(question.options.count(), 4)
        self.assertEqual(question.source_type, 'manual')
        self.assertTrue(question.in_paper)
        self.assertEqual(question.paper_order, 1)
        exam.is_published = True
        exam.save(update_fields=('is_published',))

        response = self.client.post(
            f"{reverse('manage_questions')}?edit={question.pk}",
            {
                'action': 'save_question',
                'question_id': question.pk,
                'exam': exam.pk,
                'q_type': 'desc',
                'text': 'Explain the solution.',
                'marks': 5,
            },
        )
        self.assertRedirects(
            response,
            f'{reverse("manage_questions")}?exam={exam.pk}',
        )
        question.refresh_from_db()
        self.assertEqual(question.q_type, 'desc')
        self.assertEqual(question.options.count(), 0)
        exam.refresh_from_db()
        self.assertFalse(exam.is_published)

        foreign_exam = Exam.objects.create(
            teacher=self.other_teacher,
            title='Private exam',
        )
        foreign_question = Question.objects.create(
            exam=foreign_exam,
            text='Private question',
            q_type='desc',
            marks=1,
        )
        response = self.client.post(reverse('manage_questions'), {
            'action': 'delete_question',
            'question_id': foreign_question.pk,
        })
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Question.objects.filter(pk=foreign_question.pk).exists())

        response = self.client.post(reverse('manage_questions'), {
            'action': 'delete_question',
            'question_id': question.pk,
        })
        self.assertRedirects(
            response,
            f'{reverse("manage_questions")}?exam={exam.pk}',
        )
        self.assertFalse(Question.objects.filter(pk=question.pk).exists())

    def test_questions_cannot_be_edited_or_deleted_after_attempts_start(self):
        exam = Exam.objects.create(teacher=self.teacher, title='Locked assessment')
        question = Question.objects.create(
            exam=exam,
            text='Historical question',
            q_type='desc',
        )
        student = get_user_model().objects.create_user(
            username='historical-question-student',
            password='test-password-123',
            role='student',
        )
        ExamAttempt.objects.create(student=student, exam=exam)

        edit_page = self.client.get(
            reverse('manage_questions'),
            {'exam': exam.pk, 'edit': question.pk},
        )
        self.assertRedirects(
            edit_page,
            f'{reverse("manage_questions")}?exam={exam.pk}',
        )
        edit_response = self.client.post(
            reverse('manage_questions'),
            {
                'action': 'save_question',
                'question_id': question.pk,
                'exam': exam.pk,
                'q_type': 'desc',
                'text': 'Changed historical question',
                'marks': 1,
            },
            follow=True,
        )
        self.assertContains(edit_response, 'Questions cannot be edited after student attempts have started.')

        delete_response = self.client.post(
            reverse('manage_questions'),
            {
                'action': 'delete_question',
                'question_id': question.pk,
            },
            follow=True,
        )
        self.assertContains(delete_response, 'Questions cannot be deleted after student attempts have started.')
        question.refresh_from_db()
        self.assertEqual(question.text, 'Historical question')
        self.assertTrue(Question.objects.filter(pk=question.pk).exists())

    def test_results_page_shows_empty_state_without_submissions(self):
        response = self.client.get(reverse('student_results'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No submissions yet')
        self.assertEqual(response.context['total_submissions'], 0)

    def test_results_page_shows_attempt_count_timing_and_answer_marks(self):
        exam = Exam.objects.create(
            teacher=self.teacher,
            title='Biology MCQ',
            total_marks=5,
            passing_marks=3,
        )
        question = Question.objects.create(
            exam=exam,
            text='Cell powerhouse?',
            q_type='mcq',
            marks=5,
        )
        correct_option = Option.objects.create(
            question=question,
            text='Mitochondria',
            is_correct=True,
        )
        wrong_option = Option.objects.create(
            question=question,
            text='Ribosome',
            is_correct=False,
        )
        student = get_user_model().objects.create_user(
            username='reported-student',
            password='test-password-123',
            role='student',
        )
        attempt = ExamAttempt.objects.create(
            student=student,
            exam=exam,
            attempt_number=1,
            score=0,
            is_submitted=True,
            is_graded=True,
        )
        StudentAnswer.objects.create(
            attempt=attempt,
            question=question,
            selected_option=wrong_option,
            correct_answer_text=correct_option.text,
            awarded_marks=0,
            is_correct=False,
        )

        response = self.client.get(reverse('student_results'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total_attempts'], 1)
        self.assertEqual(response.context['total_submissions'], 1)
        self.assertEqual(response.context['failed_count'], 1)
        self.assertEqual(response.context['pending_count'], 0)
        self.assertContains(response, 'reported-student')
        self.assertContains(response, 'FAILED')
        self.assertNotContains(response, 'NEEDS REVIEW')
        self.assertContains(response, 'Attempt #1')
        self.assertContains(response, 'Ribosome')
        self.assertContains(response, 'Mitochondria')
        self.assertContains(response, '0 / 5')

        attempt.tab_switches = 2
        attempt.save(update_fields=('tab_switches',))
        response = self.client.get(reverse('student_results'))
        self.assertContains(response, 'Tab switches: 2')

        self.client.force_login(self.other_teacher)
        other_teacher_results = self.client.get(reverse('student_results'))
        self.assertEqual(other_teacher_results.context['total_attempts'], 0)
        self.assertNotContains(other_teacher_results, 'Biology MCQ')

    def test_teacher_can_grade_descriptive_answers_incrementally_and_finalize_result(self):
        exam = Exam.objects.create(
            teacher=self.teacher,
            title='Mixed assessment',
            exam_type='mix',
            total_marks=10,
            passing_marks=5,
        )
        mcq = Question.objects.create(
            exam=exam,
            text='MCQ question',
            q_type='mcq',
            marks=2,
        )
        correct_option = Option.objects.create(
            question=mcq,
            text='Correct',
            is_correct=True,
        )
        first_desc = Question.objects.create(
            exam=exam,
            text='First descriptive question',
            q_type='desc',
            marks=3,
        )
        second_desc = Question.objects.create(
            exam=exam,
            text='Second descriptive question',
            q_type='desc',
            marks=5,
        )
        student = get_user_model().objects.create_user(
            username='mixed-student',
            password='test-password-123',
            role='student',
        )
        attempt = ExamAttempt.objects.create(
            student=student,
            exam=exam,
            attempt_number=1,
            score=2,
            is_submitted=True,
            is_graded=False,
        )
        StudentAnswer.objects.create(
            attempt=attempt,
            question=mcq,
            selected_option=correct_option,
            awarded_marks=2,
            is_correct=True,
        )
        first_answer = StudentAnswer.objects.create(
            attempt=attempt,
            question=first_desc,
            descriptive_text='First written answer',
        )

        page = self.client.get(reverse('student_results'))
        self.assertContains(page, 'Review descriptive answers')
        self.assertContains(page, f'name="marks_{first_desc.pk}"')
        self.assertContains(page, f'name="marks_{second_desc.pk}"')
        self.assertContains(page, 'Auto-graded marks · review pending')

        invalid = self.client.post(reverse('student_results'), {
            'action': 'grade_attempt',
            'attempt_id': attempt.pk,
            f'marks_{first_desc.pk}': 4,
        }, follow=True)
        self.assertContains(invalid, 'Marks for each answer must be between 0 and 3.')
        first_answer.refresh_from_db()
        self.assertIsNone(first_answer.awarded_marks)

        partial = self.client.post(reverse('student_results'), {
            'action': 'grade_attempt',
            'attempt_id': attempt.pk,
            f'marks_{first_desc.pk}': 2,
        }, follow=True)
        self.assertContains(partial, 'The attempt is still awaiting review.')
        attempt.refresh_from_db()
        first_answer.refresh_from_db()
        self.assertEqual(first_answer.awarded_marks, 2)
        self.assertEqual(attempt.score, 4)
        self.assertFalse(attempt.is_graded)

        completed = self.client.post(reverse('student_results'), {
            'action': 'grade_attempt',
            'attempt_id': attempt.pk,
            f'marks_{second_desc.pk}': 4,
        }, follow=True)
        self.assertContains(completed, 'All descriptive answers for mixed-student were graded.')
        attempt.refresh_from_db()
        second_answer = StudentAnswer.objects.get(
            attempt=attempt,
            question=second_desc,
        )
        self.assertEqual(second_answer.awarded_marks, 4)
        self.assertEqual(attempt.score, 8)
        self.assertTrue(attempt.is_graded)
        self.assertEqual(completed.context['pending_count'], 0)

        self.client.force_login(self.other_teacher)
        foreign_grade = self.client.post(reverse('student_results'), {
            'action': 'grade_attempt',
            'attempt_id': attempt.pk,
            f'marks_{second_desc.pk}': 5,
        })
        self.assertEqual(foreign_grade.status_code, 404)

    def test_exam_tools_use_shared_authenticated_layout(self):
        for route_name in ('create_exam', 'manage_questions', 'student_results'):
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'globalProfileToggle')
                self.assertContains(response, 'Account Settings')
                self.assertContains(response, 'dashboard-center-nav')
                self.assertContains(response, 'dashboard-notification-button')
                self.assertNotContains(response, 'theme-toggle')
                self.assertContains(response, 'accounts/css/site_theme.css')
                self.assertContains(response, 'accounts/javascript/dashboard.js')
                self.assertNotContains(response, 'exams/css/exams_dashboard.css')
                self.assertNotContains(response, 'exams/javascript/exams_ui.js')

    def test_exam_pages_require_login(self):
        self.client.logout()

        for route_name in ('create_exam', 'manage_questions', 'student_results'):
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))
                self.assertRedirects(
                    response,
                    f"{reverse('login')}?next={reverse(route_name)}",
                )

    def test_student_cannot_access_teacher_exam_tools(self):
        student = get_user_model().objects.create_user(
            username='student',
            password='test-password-123',
            role='student',
        )
        self.client.force_login(student)

        for route_name in ('create_exam', 'manage_questions', 'student_results'):
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name), follow=True)
                self.assertEqual(
                    response.redirect_chain,
                    [(reverse('student_dashboard'), 302)],
                )
                self.assertContains(response, 'Access Denied. Teachers only.')
