from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import override_settings
from django.urls import reverse

from accounts.forms import CustomeUserCreationForm, UserLoginForm
from exams.models import Exam, Question
from testing.models import ExamAttempt


class StudentDashboardTests(TestCase):
    def setUp(self):
        self.student = get_user_model().objects.create_user(
            username='learner',
            email='learner@example.com',
            password='test-password-123',
            role='student',
        )
        self.client.force_login(self.student)

    def test_dashboard_shows_real_exams_and_attempt_results(self):
        exam = Exam.objects.create(
            teacher=get_user_model().objects.create_user(
                username='teacher',
                password='test-password-123',
                role='teacher',
            ),
            title='Python Foundations',
            subject='Programming',
            is_published=True,
            total_marks=50,
            passing_marks=25,
        )
        ExamAttempt.objects.create(
            student=self.student,
            exam=exam,
            score=40,
            is_submitted=True,
            is_graded=True,
        )

        response = self.client.get(reverse('student_dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Welcome back, learner!')
        self.assertContains(response, 'Python Foundations')
        self.assertContains(response, '40 / 50')
        self.assertContains(response, 'Passed')
        self.assertContains(response, 'data-progress="80"')
        self.assertEqual(response.context['total_exams'], 1)
        self.assertEqual(response.context['completed_exams'], 1)
        self.assertEqual(response.context['average_score'], 80)
        self.assertEqual(response.context['recent_attempts'][0].score_percentage, 80)
        self.assertEqual(response.context['recent_attempts'][0].result_status, 'passed')

    def test_dashboard_uses_single_main_landmark_and_shared_sidebar(self):
        response = self.client.get(reverse('student_dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<main', count=1)
        self.assertContains(response, 'id="dashboardSidebar"')
        self.assertContains(response, 'Available Exams')
        self.assertContains(response, 'My Results')
        self.assertContains(response, 'id="dashboardSidebarToggle"')

    def test_dashboard_hides_unpublished_exams_without_an_active_attempt(self):
        draft = Exam.objects.create(
            teacher=get_user_model().objects.create_user(
                username='draft-owner',
                password='test-password-123',
                role='teacher',
            ),
            title='Teacher draft assessment',
        )
        Question.objects.create(
            exam=draft,
            text='Draft question',
            q_type='desc',
        )

        response = self.client.get(reverse('student_dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Teacher draft assessment')
        self.assertEqual(response.context['total_exams'], 0)

    def test_unsubmitted_attempt_shows_pending_and_zero_completed(self):
        exam = Exam.objects.create(
            teacher=get_user_model().objects.create_user(
                username='teacher',
                password='test-password-123',
                role='teacher',
            ),
            title='In-progress exam',
        )
        ExamAttempt.objects.create(student=self.student, exam=exam)

        response = self.client.get(reverse('student_dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'In progress')
        self.assertEqual(response.context['completed_exams'], 0)
        self.assertEqual(response.context['average_score'], 0)
        self.assertEqual(response.context['recent_attempts'][0].result_status, 'pending')

    def test_student_dashboard_focuses_on_exams_and_results(self):
        response = self.client.get(reverse('student_dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Available exams')
        self.assertContains(response, 'Recent exam results')
        self.assertNotContains(response, 'learning-card')
        self.assertNotContains(response, 'learning paths')


class ProfileSettingsTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='profile-user',
            email='profile@example.com',
            password='test-password-123',
            role='student',
        )
        self.client.force_login(self.user)

    def test_profile_settings_displays_only_the_selected_password_panel(self):
        response = self.client.get(reverse('profile_settings') + '?section=security')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Account Preferences')
        self.assertContains(response, 'Password &amp; Security')
        self.assertContains(response, 'name="old_password"')
        self.assertContains(response, 'autocomplete="current-password"')
        self.assertContains(response, 'name="new_password1"')
        self.assertContains(response, 'name="first_name"')
        self.assertContains(response, 'id="personalPanel" role="tabpanel"')
        self.assertContains(response, 'id="securityPanel" role="tabpanel"')
        self.assertContains(response, 'id="personalTab"')
        self.assertContains(response, 'id="securityTab"')
        self.assertContains(response, 'class="form-control settings-input"')
        self.assertContains(response, reverse('student_dashboard'))
        self.assertContains(response, 'globalProfileToggle')
        self.assertContains(response, 'View Profile')
        self.assertContains(response, 'Account Settings')
        self.assertContains(response, 'Help Center')
        self.assertContains(response, 'dashboard-center-nav')
        self.assertNotContains(response, 'Categories')
        self.assertNotContains(response, 'Courses')
        self.assertNotContains(response, 'dashboard-profile-theme')
        self.assertNotContains(response, 'dashboard-sidebar-toggle-label')
        self.assertNotContains(response, 'class="dashboard-icon-button theme-toggle"')
        self.assertContains(response, 'dashboard.js')
        self.assertLess(
            response.content.index(b'dashboard-notification-button'),
            response.content.index(b'id="globalProfileToggle"'),
        )

    def test_profile_settings_selects_personal_information_panel(self):
        response = self.client.get(reverse('profile_settings') + '?section=personal')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-active-section="personal"')
        self.assertContains(response, 'name="first_name"')
        self.assertContains(response, 'name="last_name"')
        self.assertContains(response, 'name="email"')
        self.assertContains(response, 'name="phone_number"')
        self.assertContains(response, 'name="old_password"')

    def test_profile_settings_is_role_agnostic_with_two_sections(self):
        self.user.role = 'teacher'
        self.user.save(update_fields=['role'])

        response = self.client.get(
            reverse('profile_settings') + '?section=personal',
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Personal Information')
        self.assertContains(response, 'Password &amp; Security')
        self.assertContains(response, 'Teacher account')
        self.assertContains(response, 'name="first_name"')
        self.assertContains(response, 'name="old_password"')

    def test_profile_settings_shows_available_completion_and_appearance_control(self):
        response = self.client.get(reverse('profile_settings') + '?section=appearance')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-active-section="appearance"')
        self.assertContains(response, 'aria-valuenow="14"')
        self.assertContains(response, 'id="appearancePanel"')
        self.assertContains(response, 'class="dashboard-icon-button theme-toggle appearance-theme-toggle"')
        self.assertNotContains(response, 'dashboard-sidebar-toggle-label')
        self.assertContains(response, 'data-profile-edit')
        self.assertContains(response, 'data-profile-save')
        self.assertContains(response, 'data-profile-cancel')

    def test_profile_completion_updates_from_saved_profile_fields(self):
        self.user.first_name = 'Taylor'
        self.user.last_name = 'Learner'
        self.user.phone_number = '+15551234567'
        self.user.college = 'EduVerse College'
        self.user.student_class = 'BCA Year 3'
        self.user.student_division = 'A'
        self.user.save(update_fields=[
            'first_name',
            'last_name',
            'phone_number',
            'college',
            'student_class',
            'student_division',
        ])

        response = self.client.get(reverse('profile_settings'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'aria-valuenow="100"')

    def test_profile_settings_updates_name_email_and_phone(self):
        response = self.client.post(reverse('profile_settings'), {
            'action': 'update_profile',
            'first_name': 'Taylor',
            'last_name': 'Learner',
            'email': 'taylor@example.com',
            'phone_number': '+15551234567',
        })

        self.assertRedirects(response, reverse('profile_settings'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Taylor')
        self.assertEqual(self.user.last_name, 'Learner')
        self.assertEqual(self.user.email, 'taylor@example.com')
        self.assertEqual(self.user.phone_number, '+15551234567')

    def test_profile_settings_rejects_invalid_email(self):
        response = self.client.post(reverse('profile_settings'), {
            'action': 'update_profile',
            'first_name': 'Taylor',
            'last_name': 'Learner',
            'email': 'not-an-email',
            'phone_number': '',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Enter a valid email address.')
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'profile@example.com')

    def test_password_change_updates_password_and_keeps_user_signed_in(self):
        response = self.client.post(reverse('profile_settings'), {
            'action': 'change_password',
            'old_password': 'test-password-123',
            'new_password1': 'N3w!Secure-42-Abc',
            'new_password2': 'N3w!Secure-42-Abc',
        })

        self.assertRedirects(response, reverse('profile_settings'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('N3w!Secure-42-Abc'))
        self.assertEqual(self.client.get(reverse('profile_settings')).status_code, 200)

    def test_profile_settings_requires_login(self):
        self.client.logout()

        response = self.client.get(reverse('profile_settings'))

        self.assertRedirects(
            response,
            f"{reverse('login')}?next={reverse('profile_settings')}",
        )


class RoleBasedAccessTests(TestCase):
    def test_dashboard_routes_require_login(self):
        for route_name in ('teacher_dashboard', 'student_dashboard'):
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))
                self.assertRedirects(
                    response,
                    f"{reverse('login')}?next={reverse(route_name)}",
                )

    def test_student_cannot_access_teacher_dashboard(self):
        student = get_user_model().objects.create_user(
            username='student',
            password='test-password-123',
            role='student',
        )
        self.client.force_login(student)

        response = self.client.get(reverse('teacher_dashboard'), follow=True)

        self.assertEqual(
            response.redirect_chain,
            [(reverse('student_dashboard'), 302)],
        )
        self.assertContains(response, 'Access Denied. Teachers only.')

    def test_teacher_cannot_access_student_dashboard(self):
        teacher = get_user_model().objects.create_user(
            username='teacher',
            password='test-password-123',
            role='teacher',
        )
        self.client.force_login(teacher)

        response = self.client.get(reverse('student_dashboard'), follow=True)

        self.assertEqual(
            response.redirect_chain,
            [(reverse('teacher_dashboard'), 302)],
        )
        self.assertContains(response, 'Access Denied. Students only.')

    def test_teacher_dashboard_uses_shared_glass_theme_and_real_overview_counts(self):
        teacher = get_user_model().objects.create_user(
            username='teacher',
            password='test-password-123',
            role='teacher',
        )
        exam = Exam.objects.create(teacher=teacher, title='Algebra', total_marks=1)
        Question.objects.create(exam=exam, text='One plus one?', q_type='desc')
        self.client.force_login(teacher)

        response = self.client.get(reverse('teacher_dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Create exam')
        self.assertContains(response, 'Recent exams')
        self.assertContains(response, 'Continue setup')
        self.assertContains(response, 'dashboard.js')
        self.assertEqual(response.context['published_exams'], 0)
        self.assertEqual(response.context['draft_exams'], 1)
        self.assertEqual(response.context['pending_reviews'], 0)
        self.assertEqual(response.context['recent_exams'][0].paper_question_count, 1)


class InformationalPageTests(TestCase):
    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_informational_pages_and_terms_routes_render(self):
        pages = {
            'about': 'OUR MISSION',
            'contact': 'Get in',
            'privacy_policy': 'Privacy',
            'terms_of_service': 'Terms of',
            'faq': 'Frequently asked',
            'terms': 'Terms of',
        }

        for route_name, expected_text in pages.items():
            with self.subTest(route=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, expected_text)
                self.assertContains(response, 'Back to Home')

    def test_homepage_promotes_the_examination_system(self):
        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Online examination system')
        self.assertContains(response, reverse('login'))
        self.assertContains(response, reverse('register'))
        self.assertContains(response, 'Create, take, and review exams with confidence.')
        self.assertContains(response, 'How It Works')
        self.assertNotContains(response, 'Courses')
        self.assertNotContains(response, 'Explore Courses')

    def test_authenticated_home_menu_shows_only_the_users_dashboard(self):
        student = get_user_model().objects.create_user(
            username='home-student',
            password='test-password-123',
            role='student',
        )
        self.client.force_login(student)

        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse('student_dashboard'))
        self.assertContains(response, reverse('profile_settings'))
        self.assertNotContains(response, 'Teacher dashboard')
        self.assertNotContains(response, 'Teacher Dashboard')

    def test_authenticated_teacher_home_menu_shows_teacher_exam_links(self):
        teacher = get_user_model().objects.create_user(
            username='home-teacher',
            password='test-password-123',
            role='teacher',
        )
        self.client.force_login(teacher)

        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse('teacher_dashboard'))
        self.assertContains(response, reverse('profile_settings'))
        self.assertContains(response, reverse('exam_list'))
        self.assertNotContains(response, 'Student Dashboard')

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_contact_form_sends_valid_message_and_redirects(self):
        response = self.client.post(reverse('contact'), {
            'name': 'Taylor Learner',
            'email': 'taylor@example.com',
            'subject': 'Exam question',
            'message': 'Could you tell me more about the practice exams?',
        })

        self.assertRedirects(response, reverse('contact'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['support@eduverse.com'])
        self.assertEqual(mail.outbox[0].reply_to, ['taylor@example.com'])
        self.assertIn('Could you tell me more about the practice exams?', mail.outbox[0].body)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_contact_form_reports_validation_errors(self):
        response = self.client.post(reverse('contact'), {
            'name': 'Taylor Learner',
            'email': 'not-an-email',
            'subject': 'Exam question',
            'message': 'Hello',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Enter a valid email address.')
        self.assertEqual(len(mail.outbox), 0)


class AuthenticationFormTests(TestCase):
    def test_auth_forms_hide_default_username_help_text(self):
        self.assertEqual(CustomeUserCreationForm().fields['username'].help_text, '')
        self.assertEqual(UserLoginForm().fields['username'].help_text, '')

    def test_auth_pages_include_password_toggle_and_requested_fields(self):
        login_response = self.client.get(reverse('login'))
        register_response = self.client.get(reverse('register'))

        self.assertEqual(login_response.status_code, 200)
        self.assertEqual(register_response.status_code, 200)
        self.assertContains(login_response, 'name="remember_me"')
        self.assertContains(login_response, 'password-toggle-icon')
        self.assertContains(register_response, 'id="id_terms" name="terms" required')
        self.assertContains(register_response, reverse('terms'))
        self.assertContains(register_response, 'password-toggle-icon')
        self.assertContains(login_response, 'accounts/javascript/auth.js')
        self.assertContains(register_response, 'accounts/javascript/auth.js')

    def test_login_returns_to_requested_internal_page(self):
        student = get_user_model().objects.create_user(
            username='requested-page-student',
            password='test-password-123',
            role='student',
        )
        requested_url = f"{reverse('student_dashboard')}#available-exams"

        login_page = self.client.get(reverse('login'), {'next': requested_url})
        self.assertContains(login_page, f'value="{requested_url}"')

        response = self.client.post(reverse('login'), {
            'username': student.username,
            'password': 'test-password-123',
            'next': requested_url,
        })

        self.assertRedirects(response, requested_url, fetch_redirect_response=False)

    def test_login_ignores_external_next_url(self):
        teacher = get_user_model().objects.create_user(
            username='safe-next-teacher',
            password='test-password-123',
            role='teacher',
        )

        response = self.client.post(reverse('login'), {
            'username': teacher.username,
            'password': 'test-password-123',
            'next': 'https://example.com/',
        })

        self.assertRedirects(response, reverse('teacher_dashboard'))
