# EduVerse — AI-Powered Online Examination & Learning Platform

![Python](https://img.shields.io/badge/Python-3.x-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-6.1.2-092E20?logo=django&logoColor=white)
![Django REST Framework](https://img.shields.io/badge/Django%20REST%20Framework-included%20badge-9C27B0?logo=django&logoColor=white)
![Bootstrap 5](https://img.shields.io/badge/Bootstrap-5.3-7952B3?logo=bootstrap&logoColor=white)
![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white)
![Google Gemini API](https://img.shields.io/badge/AI-Google%20Gemini%20API-8E75B2?logo=googlegemini&logoColor=white)

EduVerse is a web-based learning and online examination platform built with Django. It provides teacher and student portals for preparing, delivering, and reviewing exams, with AI-assisted question generation from uploaded or provided learning material.

## Key Features

- **AI Smart Question Paper Generator** — Generate questions from PDFs, raw text, and images using the Google Gemini API.
- **Role-Based Dashboards** — Separate Teacher and Student portals with role-specific workflows.
- **Exam Card Management & Timed Online Exam Interface** — Organize exams and provide students with a timed exam experience.
- **Split Student & Teacher Result Analytics** — Student-facing results and teacher-facing exam result views.

## Tech Stack

| Technology | Purpose |
|---|---|
| Python 3.x | Application runtime |
| Django 6.1.2 | Web framework, authentication, views, and ORM |
| Django REST Framework | Badge requested for the project; it is not currently listed in `requirements.txt` or configured as an installed app |
| Bootstrap 5.3 | Responsive UI components and layout, loaded from a CDN |
| SQLite | Local relational database |
| Google Gemini API (`google-genai`) | AI-assisted question generation |

## Project Structure

```text
EduVerse/
├── README.md
├── requirements.txt
├── docs/
│   └── PROJECT_OVERVIEW.md
└── eduverse_project/
    ├── manage.py
    ├── db.sqlite3
    ├── .env.example
    ├── eduverse_project/
    │   ├── settings.py
    │   ├── urls.py
    │   ├── asgi.py
    │   └── wsgi.py
    ├── accounts/
    │   ├── templates/accounts/
    │   ├── static/accounts/
    │   └── Authentication, profiles, and role-based dashboards
    ├── exams/
    │   ├── templates/exams/
    │   ├── static/exams/
    │   └── Exam authoring, question management, and Gemini generation
    └── testing/
        ├── templates/testing/
        ├── static/testing/
        └── Exam attempt and answer functionality
```

## Run Locally

From the project root, create and activate a virtual environment, then install the dependencies:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Configure `GEMINI_API_KEY` using the example environment file at `eduverse_project/.env.example`. Keep API keys private and do not commit them. Then initialize the database and start the development server:

```powershell
cd eduverse_project
python manage.py migrate
python manage.py runserver
```

Open `http://127.0.0.1:8000/` in a browser. The Django development server is intended for local development, not public production hosting.
