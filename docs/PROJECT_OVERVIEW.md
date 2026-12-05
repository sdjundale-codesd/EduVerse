# EduVerse Project Overview

This document describes the Django source currently in `eduverse_project/`. It records code behavior, not guarantees about production deployment. Secrets are intentionally omitted.

## 1. OVERVIEW

- **Purpose:** Teacher-managed online exams. Teachers create exams and questions, then students take timed exams, receive automatic MCQ marks, and see descriptive answers awaiting teacher review.
- **Python:** The repository does not pin or declare a Python version. **UNSURE** which Python version the developer intends to support.
- **Django:** `Django==6.1.2` in `requirements.txt`.
- **Other Python libraries:** `Pillow>=11,<13` (image opening and normalization), `pypdf>=5,<7` (selectable PDF text), `pytesseract>=0.3.13,<0.4` (Python wrapper for OCR). Django’s built-in auth, forms, admin, ORM, messages, email, and test libraries are also used.
- **External OCR program:** Tesseract must be installed separately; it is not installed by `pip`. `exams/smart_generation.py` looks for `TESSERACT_CMD`, then PATH, then the standard Windows install path.
- **Database:** SQLite at `eduverse_project/db.sqlite3`, configured in `eduverse_project/eduverse_project/settings.py`.
- **Installed project apps:** `accounts`, `exams`, and `testing`, plus Django admin/auth/contenttypes/sessions/messages/staticfiles.
- **Uploads:** Question-import files are read in memory; no `MEDIA_ROOT` or `MEDIA_URL` is configured.

## 2. FOLDER TREE

Important paths are relative to the repository root (`EduVerse/`). Virtual environments, cache folders, and `.git` are excluded.

```text
EduVerse/
├── requirements.txt                         Python package pins/ranges
├── docs/
│   └── PROJECT_OVERVIEW.md                  This project guide
└── eduverse_project/
    ├── manage.py                             Django management entry point
    ├── db.sqlite3                            Local SQLite database (contains local data)
    ├── eduverse_project/
    │   ├── settings.py                       App, database, auth, static and security settings
    │   ├── urls.py                            Root URL routing
    │   ├── asgi.py / wsgi.py                  ASGI and WSGI entry points
    │   └── __init__.py                        Python package marker
    ├── accounts/
    │   ├── models.py                          Custom user model and profile fields
    │   ├── forms.py                            Signup, profile, password, login and contact forms
    │   ├── views.py                            Auth, dashboards, profile and information pages
    │   ├── decorators.py                       Login and role access checks
    │   ├── urls.py                             Accounts and dashboard URL routes
    │   ├── admin.py / apps.py                  Admin registration and app configuration
    │   ├── tests.py                            Account, role, dashboard and information-page tests
    │   ├── migrations/                         Two schema migrations
    │   ├── templates/accounts/                 Account, dashboard and informational HTML pages
    │   └── static/accounts/                    Account CSS, theme/dashboard/auth JS and one SVG
    ├── exams/
    │   ├── models.py                           Exam, Question and Option tables
    │   ├── forms.py                             Exam, manual-question and import forms
    │   ├── views.py                             Teacher exam/question/result workflow
    │   ├── urls.py                              Exam authoring, preview and results routes
    │   ├── utils.py                             Exam readiness validation
    │   ├── smart_generation.py                  PDF/image/text extraction and question parser
    │   ├── admin.py / apps.py                  Admin registration and app configuration
    │   ├── tests.py                             Teacher exam workflow tests
    │   ├── migrations/                         Seven schema/data migrations
    │   ├── templates/exams/                    Authoring, preview, listing and results pages
    │   └── static/exams/                        Exam management and results CSS
    └── testing/
        ├── models.py                           ExamAttempt and StudentAnswer tables
        ├── views.py                             Student exam page and JSON attempt API
        ├── urls.py                              Exam hub and attempt API routes
        ├── admin.py / apps.py                  Django app configuration/admin module
        ├── tests.py                             Student attempt and API tests
        ├── migrations/                         Five schema/data migrations
        ├── templates/testing/exam_hub.html      Student exam workspace shell
        └── static/testing/                      Attempt UI CSS and JavaScript
```

### Migration files

- `accounts/migrations/`: `0001_initial.py`; `0002_customeuser_college_customeuser_student_class_and_more.py`.
- `exams/migrations/`: `0001_initial.py`; `0002_exam_instructions_exam_passing_marks_exam_subject.py`; `0003_exam_delivery_mode_exam_max_attempts_and_more.py`; `0004_exam_exam_max_attempts_positive_or_unlimited.py`; `0005_exam_is_published.py`; `0006_question_source_paper_order_and_selection.py`; `0007_exam_scheduled_start_exam_target_class.py`.
- `testing/migrations/`: `0001_initial.py`; `0002_examattempt_is_graded_examattempt_started_at_and_more.py`; `0003_remove_examattempt_unique_student_exam_attempt_and_more.py`; `0004_studentanswer_correct_answer_text_and_more.py`; `0005_backfill_mcq_attempt_results.py`.

## 3. PER APP

### `accounts`

#### Model

`accounts/models.py:CustomeUser` extends Django `AbstractUser`. It inherits Django user fields such as username, password hash, first/last name, email, staff/superuser/active flags and timestamps. Added fields:

| Field | Type / behavior |
|---|---|
| `role` | `CharField(max_length=10)`; choices `teacher` / `student`; defaults to `student`. |
| `phone_number` | `CharField(max_length=15)`, nullable and blank. |
| `student_class` | `CharField(max_length=100)`, blank. |
| `student_division` | `CharField(max_length=30)`, blank. |
| `college` | `CharField(max_length=150)`, blank. |
| `teaching_classes` | `JSONField(default=list, blank=True)`; stores a list of strings. |
| `teaching_subjects` | `JSONField(default=list, blank=True)`; stores a list of strings. |

`AUTH_USER_MODEL` is `accounts.CustomeUser`. Related exam/attempt foreign keys refer to this user model. Public signup allows the registrant to choose student or teacher; there is no approval or email-verification state in the signup flow.

#### Forms (`accounts/forms.py`)

- `CustomeUserCreationForm`: Django `UserCreationForm` with username, email, role, phone number, and inherited password/password-confirmation fields. Django handles password matching, username uniqueness and password validators.
- `UserLoginForm`: Django `AuthenticationForm`; username help text is hidden. Authentication is handled by Django.
- `ProfileSettingsForm`: model form for first name, last name, email, phone and role-specific academic fields. The personal section shows name/email/phone; academic section shows college plus student class/division or teacher classes/subjects. Teacher classes and subjects accept comma- or newline-separated values; blank values are removed and duplicates are removed while keeping order.
- `ProfilePasswordChangeForm`: Django password-change form with old password, new password and confirmation; Django’s configured password validators apply.
- `ContactForm`: name (100 chars), email, subject (180 chars), message (5000 chars). Django validates email and field length.

#### Views, URLs and effects

All URLs below are rooted at `/`. Unless specified, pages accept GET and POST as applicable, and data changes happen only on valid POST.

| View / URL name | URL and methods | Access; page/result; database effect |
|---|---|---|
| `home` / `home` | `/` GET | Public; renders `accounts/home.html`; no write. |
| `register` / `register` | `/register/` GET, POST | Public; renders `accounts/register.html`; valid form creates an active `CustomeUser` using the selected role, then redirects home. No verification/approval step. |
| `user_login` / `login` | `/login/` GET, POST | Public; renders `accounts/login.html`; authenticates and creates a login session. A safe same-host `next` URL is honored; otherwise teacher/student role selects its dashboard. |
| `logout_user` / `logout` | `/logout/` (no method restriction) | No explicit login/role decorator; logs out and redirects to login. Because it has no POST-only guard, a GET can log out. |
| `teacher_dashboard` / `teacher_dashboard` | `/teacher-dashboard/` GET | Teacher only (`teacher_required`); renders `accounts/teacher_dashboard.html`; reads teacher’s published/draft exam counts, pending reviews and recent exams. No write. |
| `student_dashboard` / `student_dashboard` | `/student-dashboard/` GET | Student only (`student_required`); renders `accounts/student_dashboard.html`; reads published exams, the student’s active attempt, recent attempts, completion count and average graded score. No write. |
| `profile_settings` / `profile_settings` | `/profile-settings/` GET, POST | Any logged-in user; renders `accounts/profile_settings.html`; valid POST updates profile or academic fields, or changes password. Password change refreshes the current session hash. Appearance is selected by `?section=appearance`; theme choice is handled client-side. |
| `about` / `about` | `/about/` GET | Public; renders `accounts/about.html`; no write. |
| `faq` / `faq` | `/faq/` GET | Public; renders `accounts/faq.html`; no write. |
| `contact` / `contact` | `/contact/` GET, POST | Public; renders `accounts/contact.html`; valid POST attempts to email `support@eduverse.com`; no application model stores the message. |
| `privacy_policy` / `privacy_policy` | `/privacy-policy/` GET | Public; renders `accounts/privacy_policy.html`; no write. |
| `terms_of_service` / `terms_of_service` | `/terms-of-service/` GET | Public; renders `accounts/terms_of_service.html`; no write. |
| `terms` / `terms` | `/terms/` GET | Public; calls `terms_of_service` and renders the same terms-of-service template; no write. |

`accounts/decorators.py:role_required` wraps role pages with Django `login_required` and redirects a logged-in wrong-role user to the opposite dashboard. `teacher_required` and `student_required` are configured instances.

### `exams`

#### Models (`exams/models.py`)

| Model / field | Type, choices and relationship |
|---|---|
| `Exam.teacher` | FK to configured user; nullable/blank; `SET_NULL`; reverse name `exams_created`. |
| `Exam.title` | `CharField(200)`. |
| `Exam.subject` | `CharField(100)`, default `General`. |
| `Exam.target_class` | `CharField(100)`, blank. This is descriptive metadata; current student listing does not enforce a class match. |
| `Exam.exam_type` | `CharField(10)` choices `mcq`, `desc`, `mix`; default `mcq`. |
| `Exam.is_published` | Boolean, default false. |
| `Exam.delivery_mode` | `CharField(10)` choices `live` / `recorded`; default `recorded`. |
| `Exam.max_attempts` | Nullable/blank `PositiveIntegerField`, default 2; check constraint permits NULL or >=1. Live exams are limited to one attempt in form/business logic. |
| `Exam.total_marks`, `passing_marks`, `duration_minutes` | Integer fields, defaults 100, 50, 60. Form validates total >=1, passing >=0 and passing <= total; duration >=1. |
| `Exam.scheduled_start` | Nullable/blank `DateTimeField`. Live exam form requires it; non-live mode clears it. |
| `Exam.instructions` | Blank `TextField`. |
| `Exam.created_at` | `DateTimeField(auto_now_add=True)`. |
| `Question.exam` | FK to `Exam`, `CASCADE`, reverse `questions`. |
| `Question.text` | `TextField`. |
| `Question.q_type` | `CharField(10)` choices `mcq` / `desc`. |
| `Question.marks` | `IntegerField`, default 1. |
| `Question.source_type` | `CharField(10)` choices `manual`, `pdf`, `text`, `image`; default manual. |
| `Question.in_paper` | Boolean, default true; separates final paper questions from generated pool. |
| `Question.paper_order` | Nullable/blank `PositiveIntegerField`. |
| `Option.question` | FK to `Question`, `CASCADE`, reverse `options`. |
| `Option.text` | `CharField(200)`. |
| `Option.is_correct` | Boolean, default false. Readiness requires exactly one correct option for an MCQ. |

#### Forms (`exams/forms.py`)

- `ExamForm`: title, subject, target class, type, mode, scheduled start, max attempts, total/passing marks, instructions and `duration` (mapped to model `duration_minutes`). Validates live scheduling/one attempt, positive duration/marks, and passing marks not above total. `max_attempts` may be blank for unlimited practice attempts.
- `QuestionForm`: only offers exams owned by the current teacher; question type, text, A-D options, correct-option label and marks. Requires all four options and one selected correct label for MCQs; descriptive questions do not require options. Marks minimum is 1.
- `SmartQuestionGenerationForm`: teacher-owned exam, source (`pdf`, `text`, `image`), pasted text or uploaded file. Text maximum 100,000 chars; upload maximum 8 MB; extension allow-list for PDF/image. It checks required source/file and extension. Content is then validated by `smart_generation.py`.

#### Views, URLs and effects

All `/exams/` routes require a teacher role.

| View / URL name | URL; methods | Behavior, template and database effect |
|---|---|---|
| `exam_list` / `exam_list` | `/exams/` GET, POST | Renders `exams/exam_list.html`. POST toggles publish state after readiness checks or deletes an exam if it has no attempts. Deleting an exam cascades to its questions/options. |
| `create_exam` / `create_exam` | `/exams/create-exam/` GET, POST | Renders `exams/create_exam.html`; creates/updates a teacher-owned exam. New exams begin as drafts and redirect to question management. Existing exams cannot be edited after attempts start. Also handles delete and publication actions. |
| `manage_questions` / `manage_questions` | `/exams/manage-questions/` GET, POST | Renders `exams/manage_questions.html` and `exams/partials/paper_question_card.html`. Adds/edits/deletes manual questions; parses imported questions into a generated pool; moves chosen questions into final paper and saves order; may clear unused generated pool; supports publication. Question/options and paper selection are written transactionally. Question/paper changes are blocked after attempts exist; changes to a published paper unpublish it for review. |
| `exam_preview` / `exam_preview` | `/exams/<exam_id>/preview/` GET | Renders `exams/exam_preview.html` for an owned exam; shows final questions, paper marks, readiness and attempt status. No write by the view. Its publish form posts to `exam_list`. |
| `student_results` / `student_results` | `/exams/student-results/` GET, POST | Renders `exams/student_results.html` with teacher-owned attempts and answer details. POST `grade_attempt` saves descriptive marks (whole integers from zero through question marks), recalculates score and marks the attempt fully graded only after all descriptive questions are graded. |

`exams/views.py:_toggle_exam_publication` is shared publication logic. `exams/views.py:_teacher_exam_cards` supplies exam card readiness/attempt metadata. `exams/utils.py:is_exam_ready` requires at least one final-paper question, question marks summing exactly to exam total, compatible exam/question types, and exactly one correct option plus at least two options for each MCQ. `mix` must contain both question types.

### `testing`

#### Models (`testing/models.py`)

| Model / field | Type and relationship |
|---|---|
| `ExamAttempt.student` | FK to `CustomeUser`, cascade delete. |
| `ExamAttempt.exam` | FK to `Exam`, cascade delete. |
| `ExamAttempt.attempt_number` | `PositiveIntegerField`, default 1. Unique constraint on student + exam + attempt number. |
| `ExamAttempt.score` | Integer, default 0. |
| `ExamAttempt.tab_switches` | Integer, default 0. |
| `ExamAttempt.is_submitted`, `is_graded` | Boolean fields, default false. |
| `ExamAttempt.started_at` | DateTime, default `timezone.now`. |
| `ExamAttempt.submitted_at` | Nullable/blank DateTime. |
| `StudentAnswer.attempt` | FK to attempt, cascade delete, reverse `answers`. |
| `StudentAnswer.question` | FK to question, cascade delete. |
| `StudentAnswer.selected_option` | Nullable/blank FK to Option, `SET_NULL`. |
| `StudentAnswer.descriptive_text`, `correct_answer_text` | Nullable/blank `TextField`; correct answer text defaults blank. |
| `StudentAnswer.awarded_marks` | Nullable/blank `PositiveIntegerField`. |
| `StudentAnswer.is_correct` | Nullable/blank Boolean. |
| Constraint | Unique attempt + question answer. |

#### Views and URLs

URLs below are rooted at `/testing/`. HTML views use `student_required`; API views return JSON and manually return HTTP 401 for anonymous requests and 403 for non-students. API routes also restrict HTTP methods.

| View / URL name | URL; methods | Behavior, template and database effect |
|---|---|---|
| `exam_hub` / `exam_hub` | `/testing/exams/` GET | Student-only shell `testing/exam_hub.html`; no write. JS fetches exam list and handles the attempt UI. |
| `take_exam` / `take_exam` | `/testing/exams/<exam_id>/take/` GET | Student-only redirect to the exam hub with selected exam query; no write. |
| `exam_list_api` / `student_exam_list_api` | `/testing/api/exams/` GET | Returns ready, published exams plus the student’s own in-progress exams, attempt counts/limits and availability. No write. |
| `start_exam_api` / `start_exam_api` | `/testing/api/exams/<exam_id>/start/` POST | Checks readiness, publication/schedule/attempt limit; resumes the student’s active attempt when one exists, auto-submitting it if expired; otherwise creates an attempt. Returns question/options payload and deadline. |
| `save_attempt_api` / `save_attempt_api` | `/testing/api/attempts/<attempt_id>/save/` POST | Checks attempt belongs to student, is open and before deadline; validates answer IDs/text; upserts answers. On expiry it submits instead. |
| `submit_attempt_api` / `submit_attempt_api` | `/testing/api/attempts/<attempt_id>/submit/` POST | Validates and saves submitted answers, applies MCQ grading, records submit time and optional tab-switch count; idempotent for already-submitted attempts. |
| `attempt_result_api` / `attempt_result_api` | `/testing/api/attempts/<attempt_id>/result/` GET | Returns result/review data only for the owning student and submitted attempt. No write. |

Private helpers in `testing/views.py`: `_api_student_required`, `_exam_attempt_limit`, `_attempt_deadline`, `_question_list`, `_result_payload`, `_submit_attempt`, `_parse_answer_payload`, `_save_answers`, `_attempt_question_payload`.

## 4. TEMPLATES & STATIC

All paths below are under `eduverse_project/`. Shared static assets: `accounts/static/accounts/css/site_theme.css`, `accounts/static/accounts/javascript/theme.js`, and dashboard templates’ `dashboard.js`. Exam management pages use `exams/static/exams/css/exam_management.css`; results use `student_results.css`; the attempt app uses `testing/static/testing/css/exam_attempt.css` and `javascript/exam_attempt.js`.

| Template | What the user sees / view | CSS and JavaScript |
|---|---|---|
| `accounts/templates/accounts/home.html` | Public landing page; `accounts.views.home`. | `site_theme.css`, `info_pages.css`, `theme.js`. |
| `register.html` | Signup form; `register`. | `register.css`, `site_theme.css`, `theme.js`, `auth.js`. |
| `login.html` | Login form; `user_login`. | `login.css`, `site_theme.css`, `theme.js`, `auth.js`. |
| `base_dashboard.html` | Shared authenticated dashboard navigation/profile/theme shell; parent for account dashboards and exam/testing bases. | `site_theme.css`, `theme.js`, `dashboard.js`. |
| `teacher_dashboard.html` | Teacher stats, recent exams and review links; `teacher_dashboard`. | Shared dashboard CSS/JS from base. |
| `student_dashboard.html` | Exam cards, summary stats and recent attempts; `student_dashboard`. | Shared dashboard CSS/JS from base. |
| `profile_settings.html` | Personal, academic, password and appearance settings; `profile_settings`. | Shared dashboard CSS/JS from base. |
| `info_page_base.html` | Shared layout for public informational pages. | `site_theme.css`, `info_pages.css`, `theme.js`. |
| `about.html` | About information; `about`. | Inherits info-page assets. |
| `contact.html` | Contact form/details; `contact`. | Inherits info-page assets. |
| `faq.html` | FAQ content; `faq`. | Inherits info-page assets. |
| `privacy_policy.html` | Privacy content; `privacy_policy`. | Inherits info-page assets. |
| `terms_of_service.html` | Terms content; `terms_of_service` and `/terms/`. | Inherits info-page assets. |
| `terms.html` | Older/alternate terms page file. No view routes directly to this file in current `accounts.views`; the active terms view renders `terms_of_service.html`. | `terms.css`; likely unused/dead template. |
| `exams/templates/exams/base.html` | Exam section layout/navigation extending account dashboard shell. | Shared base dashboard assets. |
| `create_exam.html` | Exam metadata create/edit form; `create_exam`. | `exam_management.css`. |
| `exam_list.html` | Teacher exam list with status/actions; `exam_list`. | `exam_management.css`. |
| `manage_questions.html` | Manual question editor, import form, generated pool and final paper ordering; `manage_questions`. | `exam_management.css`. |
| `partials/paper_question_card.html` | Reusable final-paper question card included in question management; no separate view. | `exam_management.css`. |
| `exam_preview.html` | Paper preview and publication controls; `exam_preview`. | `exam_management.css`. |
| `student_results.html` | Attempt table/review and descriptive marking controls; `student_results`. | `student_results.css`. |
| `testing/templates/testing/exam_hub.html` | Student exam picker, live attempt shell, question nav, timer and result review; `exam_hub`. | `exam_attempt.css`, `exam_attempt.js`. |

Other account static files: `accounts/static/accounts/css/info_pages.css`, `login.css`, `register.css`, `terms.css`; JS `auth.js`, `dashboard.js`, `theme.js`; illustration `accounts/static/accounts/images/teacher-illustration.svg`. `exams/static/exams/css/student_results.css` and `exam_management.css` are the only exam app static files. No test framework or bundler is configured in the inspected requirements.

## 5. REAL USER JOURNEYS

### a) New user registers and logs in

1. Open `/register/` (`register.html`) and submit username, email, role, phone and passwords. `accounts.views.register` validates `CustomeUserCreationForm` and creates the user in the database.
2. The role is selected at signup (`student` or `teacher`); Django sets the new account active by default. No teacher approval, OTP, email verification or role proof is implemented.
3. Registration redirects to `/`. User opens `/login/` and submits credentials. `accounts.views.user_login` authenticates and stores the session; teacher goes to `/teacher-dashboard/`, student to `/student-dashboard/` (or a safe same-host `next` destination).

### b) Teacher creates, prepares, publishes and reviews an exam

1. Open `/teacher-dashboard/`; teacher sees summary/recent exams. Use navigation or quick action to `/exams/create-exam/`.
2. Submit exam title, subject, target class, exam type, delivery mode, schedule (live only), attempt cap, total/passing marks, duration and instructions. `exams.views.create_exam` saves an `Exam` draft and redirects to `/exams/manage-questions/?exam=<id>`.
3. Add questions on `/exams/manage-questions/?exam=<id>`:
   - **Manual:** submit `QuestionForm`; MCQ creates a Question and four Options; descriptive creates a Question only. Records are saved to `Question`/`Option`.
   - **Import/smart generation:** choose source PDF, image OCR or pasted text and submit. Extracted text is parsed into generated `Question`/`Option` records with `in_paper=False` (Section A pool). It does not call a generative AI model; it parses formatted questions already present in source text.
4. Choose questions from generated pool, keep manual questions, and submit final order. `manage_questions` saves `in_paper` and `paper_order`; a previously published exam is unpublished if paper content/order changes.
5. Open `/exams/<id>/preview/`; review final paper and marks. Publish through the preview form (POSTs to `/exams/`, `exam_list`). Publication requires `is_exam_ready` to pass.
6. Students submit attempts. Teacher opens `/exams/student-results/`, optionally filters by exam, reviews answers and enters marks for descriptive responses. POST `grade_attempt` saves awarded marks and updates `ExamAttempt.score` / `is_graded`.

### c) Student finds and attempts an exam

1. Open `/student-dashboard/` to view published exams and summary, or `/testing/exams/` for the interactive exam hub. The available-exams API includes all published ready exams; `target_class` is shown as metadata but is not used to restrict access.
2. Click **Start exam** (or resume). JavaScript POSTs `/testing/api/exams/<id>/start/`; server checks role, publish/readiness, scheduled time and attempt limit, then creates or resumes `ExamAttempt` and returns ordered questions/options.
3. Select MCQ options or type descriptive answers. JS schedules saves to `/testing/api/attempts/<attempt-id>/save/`; server validates ownership and answer/question relationships and upserts `StudentAnswer`.
4. Timer reaches zero or student clicks **Submit exam**. JS POSTs `/testing/api/attempts/<attempt-id>/submit/`; server checks time and submitted state, saves final payload, calculates MCQ marks and stores submission timestamp.
5. Result is returned inline in the exam hub, with question review. Descriptive marks remain pending until teacher grades them. Student can later use **View latest result**; `/testing/api/attempts/<attempt-id>/result/` returns only their own submitted result.

## 6. EXAM ATTEMPT LOGIC

- **Timer:** browser displays a one-second countdown using deadline returned by the server. Server computes deadline as `started_at + exam.duration_minutes` and enforces it during save/submit/start-resume. Client clock is presentation only; server checks the deadline.
- **Autosave:** `exam_attempt.js` debounces answer saves and also provides **Save now**. Saves are asynchronous; user needs network connectivity. No offline queue/local persistence was found.
- **Tab switching:** JavaScript listens for `visibilitychange`; when page becomes hidden during an active attempt, it submits automatically with `X-Exam-Tab-Switch: true`. Server increments `tab_switches`. `beforeunload` displays a browser warning. This is a basic deterrent, not tamper-proof anti-cheat; client JS can be bypassed or network loss can interrupt the automatic request.
- **MCQ score:** correct selected option earns all question marks; wrong or unanswered earns zero. MCQ answer is marked true/false.
- **Descriptive score:** no automatic semantic grading. Descriptive response stores text with `awarded_marks=None`; attempt remains ungraded until teacher enters whole-number marks, inclusive from zero to question maximum. Score is recalculated from stored awarded marks. Attempt becomes fully graded after every descriptive question has a mark.
- **Exam readiness:** final paper must contain questions; sum of question marks must equal `Exam.total_marks`; exam type must match questions (mix requires both); each MCQ needs at least two options and exactly one marked correct.
- **Attempt rules:** live mode one attempt. Recorded mode follows configured `max_attempts`; blank means unlimited. Attempt number is unique per student and exam. Active attempt can be resumed, and expired attempts are submitted on server-side checks.

## 7. SMART GENERATION / IMPORT

Implementation: `exams/smart_generation.py`, called from `exams.views.manage_questions`.

1. `SmartQuestionGenerationForm` accepts text, PDF or image, verifies required input, file extension and size (8 MB max).
2. `read_uploaded_file` reads at most 8 MB + 1 byte and closes the upload.
3. **PDF:** `extract_pdf_text` checks PDF signature, uses `pypdf.PdfReader`, rejects encrypted files and PDFs above 30 pages, then extracts selectable page text. Scanned PDFs do not receive automatic OCR; user must provide image OCR separately. Extracted text is limited to 100,000 chars.
4. **Image OCR:** Pillow opens/normalizes supported images (PNG/JPG/JPEG/WEBP/BMP/TIF/TIFF), rejects >20 megapixels, then `pytesseract.image_to_string(..., config='--psm 6', timeout=20)` calls external Tesseract. OCR errors/no readable text produce an import error. OCR accuracy depends on source quality and language/model setup; no language override is set here.
5. **Pasted text:** passed directly to parser, maximum 100,000 chars.
6. `parse_questions` expects questions starting on a line like `1. Question text` or `Q1. Question text`. MCQ options use `A)`, `A.`, `A:` or `(A)` style, one per line. Correct option needs a line such as `Answer: B`, `Correct: B`, or `Ans B`, and the label must match a listed option. Continuation lines append to question or most recent option. Questions with no options are treated as descriptive.
7. Parser limits an import to 200 questions and option text to 200 chars. MCQs need at least two options, a matching answer, non-empty options and no duplicate option labels. Existing final-paper types and generated types are checked against exam type. Parsed questions are saved to the generated pool (`in_paper=False`), then teacher selects the final paper manually.

Possible import errors include invalid/corrupt/encrypted/too-long PDF, scanned PDF with no selectable text, invalid image/too many pixels, missing Tesseract or OCR timeout/read failure, empty text, malformed/missing numbered questions, malformed/duplicate/missing options, missing or mismatching answer label, unsupported exam/question type, oversized file/text, or >200 questions. OCR may turn a clear-looking source into malformed labels; the parser intentionally reports strict format errors rather than guessing answer keys. This is deterministic extraction/parsing, not AI question creation.

## 8. PERMISSIONS & SECURITY

| Page/API | Anonymous | Student | Teacher | Django admin/staff |
|---|---|---|---|---|
| Landing, signup/login, About/FAQ/Contact/Privacy/Terms | Open | Open | Open | Open |
| `/teacher-dashboard/`, all `/exams/` teacher routes | Redirects to login | Redirects to student dashboard with denial message | Open for logged-in teacher; objects are filtered by owner | Not by staff status alone; role must be teacher |
| `/student-dashboard/`, `/testing/exams/`, `/testing/exams/<id>/take/` | Redirects to login | Open | Redirects to teacher dashboard with denial message | Not by staff status alone; role must be student |
| `/testing/api/exams/` and `/testing/api/exams/<id>/start/` | JSON 401 | Open | JSON 403 | JSON 403 unless role is student |
| `/testing/api/attempts/<id>/save/submit/result/` | JSON 401 | Only own attempt; 404/permission error for others | JSON 403 | JSON 403 unless role is student (and attempt is owned) |
| `/profile-settings/` | Redirects to login | Open for self | Open for self | Open for self when authenticated |
| `/admin/` | Django admin login | Requires Django staff/superuser | Requires Django staff/superuser | Available according to Django staff/superuser flags |
| `/logout/` | Open | Open | Open | Open |

Security behavior present: Django CSRF middleware, session/auth middleware, Django password validators, same-host validation for `next`, teacher-owned exam/queryset checks, attempt ownership checks, and transactional updates on important authoring/grading actions. API ownership errors are intentionally not detailed for foreign attempts.

Security limitations visible in source: public registration accepts the teacher role; accounts become active without verification; logout is not POST-only; `DEBUG=True`; `ALLOWED_HOSTS=[]`; `SECRET_KEY` is hardcoded in `settings.py` (value omitted here); no HTTPS/proxy/security-cookie production configuration is shown; class metadata does not restrict student access; tab-switch enforcement relies partly on client JavaScript. This repository is configured like a development project, not production-ready deployment configuration.

## 9. SETTINGS

File: `eduverse_project/eduverse_project/settings.py`.

- `BASE_DIR` is the `eduverse_project/` directory containing `manage.py`.
- `SECRET_KEY`: `[hidden]` (currently hardcoded in settings; never copy its value into documentation or commits).
- `DEBUG=True`; `ALLOWED_HOSTS=[]`.
- Installed apps: Django admin/auth/contenttypes/sessions/messages/staticfiles; `accounts`, `exams`, `testing`.
- Middleware: Security, Session, Common, CSRF, Authentication, Messages, XFrameOptions.
- Template engine searches app templates (`APP_DIRS=True`); global `DIRS` is empty.
- Database: SQLite `BASE_DIR / 'db.sqlite3'`.
- User model: `accounts.CustomeUser`; login route name `login`.
- `CSRF_TRUSTED_ORIGINS` includes local `http://127.0.0.1:8000`.
- `STATIC_URL='static/'`; no `STATIC_ROOT`, `MEDIA_ROOT` or `MEDIA_URL` was found in settings.
- `LANGUAGE_CODE='en-us'`, `TIME_ZONE='Asia/Kolkata'`, `USE_I18N=True`, `USE_TZ=True`.
- Four standard Django password validators are configured: user-attribute similarity, minimum length, common password and numeric password.
- `MAILERS` is defined with a console backend, but Django’s standard setting name is `EMAIL_BACKEND`; `EMAIL_BACKEND` is not set in this file. The actual contact-email backend therefore falls back to Django’s default unless overridden externally. **UNSURE** whether the project intended `MAILERS` to be used.
- No `.env` values are recorded here.

## 10. KNOWN PROBLEMS / LIMITATIONS

- Signup lets anyone select Teacher; there is no approval, institutional verification, or email confirmation.
- Student exam listing returns all published, ready exams. `target_class`, student class and division are not compared, so class matching is currently not enforced.
- A scanned PDF has no built-in OCR path; the upload parser reports no selectable text. User must upload image pages for OCR or use text.
- Smart import requires a strict format and can reject OCR text even if it looks understandable to a person; it does not use a language model to repair or generate questions.
- OCR defaults to Tesseract `--psm 6` and does not set an OCR language. Non-English or complex layouts may be inaccurate.
- Tab-switch auto-submit is a client-side signal; browser/network conditions may prevent delivery. It is not secure proctoring.
- Attempt JS autosaves over network but has no offline draft queue. The page warns before unload, but a crash/disconnect can still lose unsaved recent input.
- Descriptive grading is entirely manual; partial grading stays pending until every descriptive question is scored.
- Teacher questions/exams become locked after an attempt exists, including attempts that may be in progress; this preserves grading integrity but offers no correction workflow.
- Profile-completion percentage is computed from a fixed set of seven values in `profile_settings`; JSON lists count as truthy when non-empty, so it is a simple completeness score rather than a validated profile quality measure.
- Contact page tries to send email, but `MAILERS` is not Django’s `EMAIL_BACKEND`; real delivery configuration is not reliably established in source. The view catches `OSError`/`SMTPException`; other configuration errors may not be covered.
- `accounts/templates/accounts/terms.html` and `accounts/static/accounts/css/terms.css` appear unused by current URL/view routing; active `/terms/` and `/terms-of-service/` render `terms_of_service.html`.
- `accounts/views.py` contains diagnostic `print()` calls in an unexpected-role login branch. The branch is normally not reached by the two declared roles.
- Several older comments/string literals show mojibake encoding in PowerShell output; inspect actual file encoding before editing these strings.
- The repository contains tests in each app, but this document does not claim the entire suite has been run. **UNSURE** about current overall test pass status.
- Production deployment readiness is not established: DEBUG, hosts, secret management, HTTPS, email, static collection, backups and database scaling need deployment-specific configuration.
- No dedicated TODO/FIXME comments were found in the scanned app/source/templates/static paths. This is a text search result, not proof that no unfinished behavior exists.

## 11. HOW TO RUN

Run commands from `EduVerse/eduverse_project/` in PowerShell. They assume Python is installed and a virtual environment is created. OCR additionally requires a system Tesseract executable.

```powershell
cd "D:\BCA 3rd year\Project\EduVerse\eduverse_project"
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r ..\requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

For image OCR, install Tesseract separately and make `tesseract.exe` available on PATH, or set `TESSERACT_CMD` to its full executable path before starting Django. On a typical Windows installation the fallback path checked in code is `C:\Program Files\Tesseract-OCR\tesseract.exe`. Confirm local setup with `tesseract --version`. PDF text extraction uses `pypdf`; scanned PDFs need OCR preprocessing via supported image input. The checked-in SQLite database may already contain local users/data; keep a backup before replacing or migrating a database in use.

Useful inspection commands:

```powershell
python manage.py check
python manage.py showmigrations
python manage.py test
```

## 12. OPEN QUESTIONS FOR A NEW DEVELOPER

- What Python minor versions are officially supported? None is pinned in `requirements.txt`.
- Should a student see every published exam, or should `target_class` and the student’s class/division restrict the exam list and API?
- Is a teacher role intentionally self-selectable for this college project, or should an administrator approve teacher accounts?
- Should scanned PDF pages be OCR-processed automatically, or should image upload remain the documented workaround?
- Which OCR languages are required? The current Tesseract call does not specify a language.
- Should parser strictness remain deterministic, or should the application offer a teacher review/repair screen for imperfect imports? There is a pool-selection screen, but parse failures currently stop the import.
- What should happen to active attempts when a teacher needs to correct a typo or remove an exam? Current rules lock exam/question changes after any attempt.
- Are descriptive questions expected to have an answer key/rubric? Current model stores no rubric or reference-answer field.
- Should exam-result release be delayed until every descriptive answer is marked? The system returns the MCQ score and pending status before that.
- What production email provider and settings are intended? Current `MAILERS` key is nonstandard, and no environment-based email configuration is visible.
- What production host, static-file server, HTTPS, secret-management and backup strategy should be used?
- `accounts/tests.py`, `exams/tests.py`, and `testing/tests.py` exist; which test command is part of the expected acceptance process, and what is its latest known result?

