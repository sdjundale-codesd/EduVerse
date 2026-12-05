import json
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from exams.models import Exam, Option, Question

from .models import ExamAttempt, StudentAnswer


class StudentExamAttemptTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.teacher = user_model.objects.create_user(
            username='exam-author',
            password='test-password-123',
            role='teacher',
        )
        self.student = user_model.objects.create_user(
            username='exam-student',
            password='test-password-123',
            role='student',
        )
        self.other_student = user_model.objects.create_user(
            username='other-exam-student',
            password='test-password-123',
            role='student',
        )
        self.exam = Exam.objects.create(
            teacher=self.teacher,
            title='Science Assessment',
            exam_type='mcq',
            is_published=True,
            delivery_mode='recorded',
            max_attempts=2,
            total_marks=6,
            passing_marks=3,
            duration_minutes=30,
        )
        self.mcq = Question.objects.create(
            exam=self.exam,
            text='Which planet is known as the Red Planet?',
            q_type='mcq',
            marks=2,
        )
        self.correct_option = Option.objects.create(
            question=self.mcq,
            text='Mars',
            is_correct=True,
        )
        self.incorrect_option = Option.objects.create(
            question=self.mcq,
            text='Venus',
            is_correct=False,
        )
        self.second_question = Question.objects.create(
            exam=self.exam,
            text='Which planet has rings?',
            q_type='mcq',
            marks=4,
        )
        self.saturn_option = Option.objects.create(
            question=self.second_question,
            text='Saturn',
            is_correct=True,
        )
        self.jupiter_option = Option.objects.create(
            question=self.second_question,
            text='Jupiter',
            is_correct=False,
        )
        self.client.force_login(self.student)
        self.hub_url = reverse('exam_hub')
        self.list_url = reverse('student_exam_list_api')

    def _start_attempt(self, exam=None):
        response = self.client.post(
            reverse('start_exam_api', args=((exam or self.exam).pk,)),
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def _answer_payload(self, option=None):
        return {
            'answers': {
                str(self.mcq.pk): option.pk if option else None,
                str(self.second_question.pk): self.saturn_option.pk,
            },
        }

    def test_hub_loads_shared_dashboard_and_testing_assets(self):
        response = self.client.get(self.hub_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="examHub"')
        self.assertContains(response, 'testing/css/exam_attempt.css')
        self.assertContains(response, 'testing/javascript/exam_attempt.js')
        self.assertContains(response, 'accounts/css/site_theme.css')

    def test_exam_list_returns_multiple_exams_and_only_own_attempt_state(self):
        second_exam = Exam.objects.create(
            teacher=self.teacher,
            title='Math Assessment',
            exam_type='mcq',
            is_published=True,
            total_marks=1,
            passing_marks=1,
        )
        question = Question.objects.create(
            exam=second_exam,
            text='One plus one?',
            q_type='mcq',
        )
        Option.objects.create(question=question, text='Two', is_correct=True)
        Option.objects.create(question=question, text='Three', is_correct=False)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        exams = response.json()['exams']
        self.assertEqual({exam['title'] for exam in exams}, {
            'Science Assessment',
            'Math Assessment',
        })
        self.assertTrue(all('is_correct' not in exam for exam in exams))
        self.assertEqual(
            next(exam for exam in exams if exam['id'] == self.exam.pk)['attempt_count'],
            0,
        )
        self.assertEqual(
            next(exam for exam in exams if exam['id'] == self.exam.pk)['target_class'],
            '',
        )

    def test_unpublished_exam_is_hidden_and_cannot_be_started(self):
        unpublished = Exam.objects.create(
            teacher=self.teacher,
            title='Teacher draft',
            exam_type='mcq',
            is_published=False,
        )
        question = Question.objects.create(
            exam=unpublished,
            text='Ready question?',
            q_type='mcq',
        )
        Option.objects.create(question=question, text='Yes', is_correct=True)
        Option.objects.create(question=question, text='No', is_correct=False)

        exams = self.client.get(self.list_url).json()['exams']
        self.assertNotIn(unpublished.pk, [exam['id'] for exam in exams])

        response = self.client.post(
            reverse('start_exam_api', args=(unpublished.pk,)),
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(ExamAttempt.objects.filter(exam=unpublished).exists())

    def test_unpublishing_blocks_new_attempt_but_allows_active_attempt_to_resume(self):
        attempt = self._start_attempt()
        self.exam.is_published = False
        self.exam.save(update_fields=('is_published',))

        resumed = self.client.post(
            reverse('start_exam_api', args=(self.exam.pk,)),
        )
        self.assertEqual(resumed.status_code, 200)
        self.assertEqual(resumed.json()['attempt_id'], attempt['attempt_id'])

        self.client.post(
            reverse('submit_attempt_api', args=(attempt['attempt_id'],)),
            data=json.dumps(self._answer_payload(self.correct_option)),
            content_type='application/json',
        )
        blocked = self.client.post(
            reverse('start_exam_api', args=(self.exam.pk,)),
        )
        self.assertEqual(blocked.status_code, 404)

    def test_start_creates_attempt_and_does_not_expose_correct_option(self):
        response = self.client.post(
            reverse('start_exam_api', args=(self.exam.pk,)),
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(len(body['questions']), 2)
        self.assertEqual(body['questions'][0]['options'][0]['text'], 'Mars')
        self.assertNotIn('is_correct', body['questions'][0]['options'][0])
        self.assertEqual(body['attempt_number'], 1)
        self.assertEqual(ExamAttempt.objects.filter(
            student=self.student,
            exam=self.exam,
        ).count(), 1)

    def test_generated_source_pool_questions_are_not_published_to_students(self):
        source_question = Question.objects.create(
            exam=self.exam,
            text='Question still waiting in source pool',
            q_type='mcq',
            source_type='pdf',
            in_paper=False,
        )
        Option.objects.create(
            question=source_question,
            text='Correct',
            is_correct=True,
        )
        Option.objects.create(
            question=source_question,
            text='Incorrect',
            is_correct=False,
        )

        exam = next(
            item
            for item in self.client.get(self.list_url).json()['exams']
            if item['id'] == self.exam.pk
        )
        self.assertEqual(exam['question_count'], 2)

        attempt = self._start_attempt()
        self.assertEqual(len(attempt['questions']), 2)
        self.assertNotIn(
            source_question.text,
            [question['text'] for question in attempt['questions']],
        )

    def test_student_receives_questions_in_saved_paper_order(self):
        self.second_question.paper_order = 1
        self.second_question.save(update_fields=('paper_order',))
        self.mcq.paper_order = 2
        self.mcq.save(update_fields=('paper_order',))

        attempt = self._start_attempt()

        self.assertEqual(
            [question['id'] for question in attempt['questions']],
            [self.second_question.pk, self.mcq.pk],
        )

    def test_answers_autosave_and_resume_on_same_spa(self):
        attempt = self._start_attempt()
        save_url = reverse('save_attempt_api', args=(attempt['attempt_id'],))
        response = self.client.post(
            save_url,
            data=json.dumps(self._answer_payload(self.correct_option)),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['saved'])

        resumed = self._start_attempt()
        self.assertEqual(resumed['attempt_id'], attempt['attempt_id'])
        self.assertEqual(
            resumed['questions'][0]['selected_option_id'],
            self.correct_option.pk,
        )

    def test_submit_returns_immediate_per_question_mcq_result(self):
        attempt = self._start_attempt()
        response = self.client.post(
            reverse('submit_attempt_api', args=(attempt['attempt_id'],)),
            data=json.dumps(self._answer_payload(self.correct_option)),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        result = response.json()['result']
        self.assertEqual(result['score'], 6)
        self.assertTrue(result['passed'])
        self.assertEqual(result['attempt_number'], 1)
        self.assertEqual(len(result['questions']), 2)
        self.assertTrue(all(question['is_correct'] for question in result['questions']))
        self.assertTrue(all(question['awarded_marks'] > 0 for question in result['questions']))
        self.assertTrue(ExamAttempt.objects.get(pk=attempt['attempt_id']).is_graded)

    def test_tab_switch_submits_attempt_and_is_recorded_once(self):
        attempt = self._start_attempt()
        submit_url = reverse('submit_attempt_api', args=(attempt['attempt_id'],))
        response = self.client.post(
            submit_url,
            data=json.dumps(self._answer_payload(self.correct_option)),
            content_type='application/json',
            HTTP_X_EXAM_TAB_SWITCH='true',
        )

        self.assertEqual(response.status_code, 200)
        result = response.json()['result']
        self.assertEqual(result['tab_switches'], 1)
        attempt_record = ExamAttempt.objects.get(pk=attempt['attempt_id'])
        self.assertTrue(attempt_record.is_submitted)
        self.assertEqual(attempt_record.tab_switches, 1)
        self.assertEqual(attempt_record.score, 6)

        repeated_submit = self.client.post(
            submit_url,
            data=json.dumps(self._answer_payload(self.correct_option)),
            content_type='application/json',
            HTTP_X_EXAM_TAB_SWITCH='true',
        )
        attempt_record.refresh_from_db()
        self.assertEqual(repeated_submit.status_code, 200)
        self.assertEqual(attempt_record.tab_switches, 1)

    def test_mixed_exam_saves_descriptive_answer_and_marks_it_pending(self):
        mixed_exam = Exam.objects.create(
            teacher=self.teacher,
            title='Science Written Assessment',
            exam_type='mix',
            is_published=True,
            total_marks=5,
            passing_marks=2,
            duration_minutes=30,
        )
        mcq = Question.objects.create(
            exam=mixed_exam,
            text='Which planet is known as the Red Planet?',
            q_type='mcq',
            marks=2,
        )
        correct_option = Option.objects.create(
            question=mcq,
            text='Mars',
            is_correct=True,
        )
        Option.objects.create(question=mcq, text='Venus', is_correct=False)
        descriptive = Question.objects.create(
            exam=mixed_exam,
            text='Explain why plants need sunlight.',
            q_type='desc',
            marks=3,
        )
        attempt = self._start_attempt(mixed_exam)
        answer_payload = {
            'answers': {
                str(mcq.pk): correct_option.pk,
                str(descriptive.pk): 'Sunlight provides energy for photosynthesis.',
            },
        }

        saved = self.client.post(
            reverse('save_attempt_api', args=(attempt['attempt_id'],)),
            data=json.dumps(answer_payload),
            content_type='application/json',
        )
        self.assertEqual(saved.status_code, 200)
        resumed = self._start_attempt(mixed_exam)
        resumed_questions = {question['id']: question for question in resumed['questions']}
        self.assertEqual(
            resumed_questions[descriptive.pk]['descriptive_text'],
            'Sunlight provides energy for photosynthesis.',
        )

        submitted = self.client.post(
            reverse('submit_attempt_api', args=(attempt['attempt_id'],)),
            data=json.dumps(answer_payload),
            content_type='application/json',
        )

        self.assertEqual(submitted.status_code, 200)
        result = submitted.json()['result']
        result_questions = {question['question_id']: question for question in result['questions']}
        self.assertEqual(result['score'], 2)
        self.assertFalse(result['is_graded'])
        self.assertIsNone(result['passed'])
        self.assertEqual(result_questions[mcq.pk]['awarded_marks'], 2)
        self.assertEqual(
            result_questions[descriptive.pk]['selected_answer'],
            'Sunlight provides energy for photosynthesis.',
        )
        self.assertIsNone(result_questions[descriptive.pk]['awarded_marks'])
        self.assertIsNone(result_questions[descriptive.pk]['is_correct'])

    def test_incorrect_and_unanswered_questions_receive_zero_marks(self):
        attempt = self._start_attempt()
        payload = {'answers': {str(self.mcq.pk): self.incorrect_option.pk}}

        response = self.client.post(
            reverse('submit_attempt_api', args=(attempt['attempt_id'],)),
            data=json.dumps(payload),
            content_type='application/json',
        )

        result = response.json()['result']
        self.assertEqual(result['score'], 0)
        self.assertFalse(result['questions'][0]['is_correct'])
        self.assertEqual(result['questions'][0]['awarded_marks'], 0)
        self.assertFalse(result['questions'][1]['is_correct'])
        self.assertEqual(result['questions'][1]['awarded_marks'], 0)

    def test_student_cannot_submit_option_from_another_question(self):
        attempt = self._start_attempt()
        payload = {
            'answers': {
                str(self.mcq.pk): self.saturn_option.pk,
            },
        }

        response = self.client.post(
            reverse('submit_attempt_api', args=(attempt['attempt_id'],)),
            data=json.dumps(payload),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            ExamAttempt.objects.get(pk=attempt['attempt_id']).is_submitted,
        )
        self.assertFalse(StudentAnswer.objects.exists())

    def test_live_exam_allows_exactly_one_attempt(self):
        self.exam.delivery_mode = 'live'
        self.exam.max_attempts = 5
        self.exam.save()
        attempt = self._start_attempt()
        self.client.post(
            reverse('submit_attempt_api', args=(attempt['attempt_id'],)),
            data=json.dumps(self._answer_payload(self.correct_option)),
            content_type='application/json',
        )

        blocked = self.client.post(
            reverse('start_exam_api', args=(self.exam.pk,)),
        )

        self.assertEqual(blocked.status_code, 409)
        self.assertEqual(blocked.json()['attempt_limit'], 1)

    def test_recorded_exam_limit_is_enforced_and_next_attempt_numbered(self):
        first = self._start_attempt()
        self.client.post(
            reverse('submit_attempt_api', args=(first['attempt_id'],)),
            data=json.dumps(self._answer_payload(self.correct_option)),
            content_type='application/json',
        )
        second = self._start_attempt()
        self.assertEqual(second['attempt_number'], 2)
        self.client.post(
            reverse('submit_attempt_api', args=(second['attempt_id'],)),
            data=json.dumps(self._answer_payload(self.correct_option)),
            content_type='application/json',
        )

        blocked = self.client.post(
            reverse('start_exam_api', args=(self.exam.pk,)),
        )

        self.assertEqual(blocked.status_code, 409)
        self.assertEqual(blocked.json()['attempt_count'], 2)

    def test_system_recorded_exam_allows_unlimited_attempts(self):
        self.exam.teacher = None
        self.exam.delivery_mode = 'recorded'
        self.exam.max_attempts = 1
        self.exam.save()
        for expected_number in range(1, 4):
            attempt = self._start_attempt()
            self.assertEqual(attempt['attempt_number'], expected_number)
            self.client.post(
                reverse('submit_attempt_api', args=(attempt['attempt_id'],)),
                data=json.dumps(self._answer_payload(self.correct_option)),
                content_type='application/json',
            )

    def test_expired_attempt_is_submitted_with_saved_answers(self):
        attempt_payload = self._start_attempt()
        attempt = ExamAttempt.objects.get(pk=attempt_payload['attempt_id'])
        saved = self.client.post(
            reverse('save_attempt_api', args=(attempt.pk,)),
            data=json.dumps(self._answer_payload(self.correct_option)),
            content_type='application/json',
        )
        self.assertEqual(saved.status_code, 200)
        attempt.started_at = timezone.now() - timedelta(
            minutes=self.exam.duration_minutes + 1,
        )
        attempt.save(update_fields=('started_at',))
        save_url = reverse('save_attempt_api', args=(attempt.pk,))

        response = self.client.post(
            save_url,
            data=json.dumps(self._answer_payload(self.incorrect_option)),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['submitted'])
        self.assertTrue(response.json()['timed_out'])
        attempt.refresh_from_db()
        self.assertTrue(attempt.is_submitted)
        self.assertEqual(attempt.score, 6)
        self.assertEqual(
            StudentAnswer.objects.get(attempt=attempt, question=self.mcq).selected_option,
            self.correct_option,
        )

    def test_submit_after_deadline_ignores_answers_not_previously_saved(self):
        attempt_payload = self._start_attempt()
        attempt = ExamAttempt.objects.get(pk=attempt_payload['attempt_id'])
        attempt.started_at = timezone.now() - timedelta(
            minutes=self.exam.duration_minutes + 1,
        )
        attempt.save(update_fields=('started_at',))

        response = self.client.post(
            reverse('submit_attempt_api', args=(attempt.pk,)),
            data=json.dumps(self._answer_payload(self.correct_option)),
            content_type='application/json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['timed_out'])
        attempt.refresh_from_db()
        self.assertTrue(attempt.is_submitted)
        self.assertEqual(attempt.score, 0)
        self.assertFalse(
            StudentAnswer.objects.filter(
                attempt=attempt,
                question=self.mcq,
                selected_option=self.correct_option,
            ).exists(),
        )

    def test_student_can_view_only_their_own_result(self):
        attempt = self._start_attempt()
        self.client.post(
            reverse('submit_attempt_api', args=(attempt['attempt_id'],)),
            data=json.dumps(self._answer_payload(self.correct_option)),
            content_type='application/json',
        )
        own_result = self.client.get(
            reverse('attempt_result_api', args=(attempt['attempt_id'],)),
        )
        self.assertEqual(own_result.status_code, 200)

        self.client.force_login(self.other_student)
        foreign_result = self.client.get(
            reverse('attempt_result_api', args=(attempt['attempt_id'],)),
        )
        self.assertEqual(foreign_result.status_code, 404)

    def test_student_cannot_save_submit_or_view_another_students_attempt(self):
        attempt = self._start_attempt()
        attempt_id = attempt['attempt_id']
        self.client.force_login(self.other_student)

        save_response = self.client.post(
            reverse('save_attempt_api', args=(attempt_id,)),
            data=json.dumps(self._answer_payload(self.correct_option)),
            content_type='application/json',
        )
        submit_response = self.client.post(
            reverse('submit_attempt_api', args=(attempt_id,)),
            data=json.dumps(self._answer_payload(self.correct_option)),
            content_type='application/json',
        )
        result_response = self.client.get(
            reverse('attempt_result_api', args=(attempt_id,)),
        )

        self.assertEqual(save_response.status_code, 404)
        self.assertEqual(submit_response.status_code, 404)
        self.assertEqual(result_response.status_code, 404)
        attempt_record = ExamAttempt.objects.get(pk=attempt_id)
        self.assertFalse(attempt_record.is_submitted)
        self.assertFalse(
            StudentAnswer.objects.filter(
                attempt=attempt_record,
                selected_option=self.correct_option,
            ).exists(),
        )

    def test_teacher_cannot_start_or_modify_student_attempts(self):
        attempt = self._start_attempt()
        attempt_id = attempt['attempt_id']
        self.client.force_login(self.teacher)

        start_response = self.client.post(
            reverse('start_exam_api', args=(self.exam.pk,)),
        )
        save_response = self.client.post(
            reverse('save_attempt_api', args=(attempt_id,)),
            data=json.dumps(self._answer_payload(self.correct_option)),
            content_type='application/json',
        )
        submit_response = self.client.post(
            reverse('submit_attempt_api', args=(attempt_id,)),
            data=json.dumps(self._answer_payload(self.correct_option)),
            content_type='application/json',
        )

        self.assertEqual(start_response.status_code, 403)
        self.assertEqual(save_response.status_code, 403)
        self.assertEqual(submit_response.status_code, 403)
        self.assertFalse(ExamAttempt.objects.get(pk=attempt_id).is_submitted)

    def test_api_requires_student_authentication_and_role(self):
        self.client.logout()
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 401)

        teacher = get_user_model().objects.get(pk=self.teacher.pk)
        self.client.force_login(teacher)
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 403)

    def test_empty_exam_is_not_listed_or_startable(self):
        empty_exam = Exam.objects.create(
            teacher=self.teacher,
            title='Empty exam',
            exam_type='mcq',
            is_published=True,
        )
        exams = self.client.get(self.list_url).json()['exams']
        self.assertNotIn(empty_exam.pk, [exam['id'] for exam in exams])

        response = self.client.post(
            reverse('start_exam_api', args=(empty_exam.pk,)),
        )
        self.assertEqual(response.status_code, 400)

    def test_scheduled_live_exam_is_not_attemptable_until_start_time(self):
        self.exam.delivery_mode = 'live'
        self.exam.scheduled_start = timezone.now() + timedelta(hours=1)
        self.exam.save(update_fields=('delivery_mode', 'scheduled_start'))

        exam_data = next(
            item
            for item in self.client.get(self.list_url).json()['exams']
            if item['id'] == self.exam.pk
        )
        self.assertTrue(exam_data['is_scheduled'])
        self.assertFalse(exam_data['can_attempt'])
        self.assertEqual(
            exam_data['scheduled_start'],
            self.exam.scheduled_start.isoformat(),
        )

        early_start = self.client.post(
            reverse('start_exam_api', args=(self.exam.pk,)),
        )
        self.assertEqual(early_start.status_code, 409)
        self.assertIn('opens at', early_start.json()['error'])
        self.assertIn('IST', early_start.json()['error'])
        self.assertFalse(ExamAttempt.objects.filter(exam=self.exam).exists())

        self.exam.scheduled_start = timezone.now() - timedelta(minutes=1)
        self.exam.save(update_fields=('scheduled_start',))
        started = self.client.post(
            reverse('start_exam_api', args=(self.exam.pk,)),
        )
        self.assertEqual(started.status_code, 200)
        self.assertTrue(ExamAttempt.objects.filter(exam=self.exam).exists())

    def test_legacy_exam_link_opens_the_single_page_hub(self):
        response = self.client.get(reverse('take_exam', args=(self.exam.pk,)))

        self.assertRedirects(
            response,
            f"{reverse('exam_hub')}?exam={self.exam.pk}",
        )
