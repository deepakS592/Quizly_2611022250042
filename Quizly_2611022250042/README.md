# Quizly Online Quiz Portal

Quizly is a local Flask examination portal for instructors and students. Instructors publish multiple-choice quizzes and manage enrollment; students complete published quizzes once and see their results. The app uses ordinary HTML form requests and runs without JavaScript or external services.

## Technology

- Python 3.9+
- Flask and Jinja2
- SQLite through Python's built-in `sqlite3`
- Werkzeug password hashing (included with Flask)
- HTML and CSS; no JavaScript, client-side framework, AJAX, or external API

All authentication, validation, access control, statistics, scoring, grades, and database operations run in Flask/Python. Quiz and student forms submit through standard HTTP POST requests.

## Project structure

```text
Online_Quiz_Portal/
├── app.py
├── requirements.txt
├── README.md
├── templates/
│   ├── base.html
│   ├── login.html
│   ├── student_dashboard.html
│   ├── take_quiz.html
│   ├── result.html
│   ├── teacher_dashboard.html
│   ├── manage_quiz.html
│   └── manage_students.html
└── static/
    └── style.css
```

## Demonstration accounts

Full names appear in the interface. The existing login usernames and passwords are unchanged.

| Display name | Login username | Password | Role |
|---|---|---|---|
| Ananya Sharma | `teacher` | `Teacher@123` | Instructor (database role: `teacher`) |
| Aarav Mehta | `student1` | `Student@123` | Student |
| Riya Patel | `student2` | `Student@123` | Student |

Passwords are stored as Werkzeug hashes, never as plain text. Three consecutive failed sign-in attempts lock an account for 15 minutes. A successful sign-in resets the failure counter.

## Install and run on Windows

Open PowerShell in the `Online_Quiz_Portal` folder and run:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

If PowerShell blocks virtual-environment activation, use Command Prompt and run `.venv\Scripts\activate.bat`. Then install requirements and run the app as above. Open <http://127.0.0.1:5000>.

Flask is the only direct external Python dependency. To use a private session key outside a local demonstration, set `QUIZ_PORTAL_SECRET` in the environment before running the app.

## Database and migration

`quiz_portal.db` is created beside `app.py` on first run when there is no database. A fresh database receives the three demonstration accounts and two published five-question sample quizzes.

The SQLite tables are:

- **Users**: full name, username, password hash, role, failed-login counter, and lock expiry.
- **Quizzes**: title, description, draft/published status, creator, and creation time.
- **Questions**: quiz reference, question text, four options, and correct option.
- **Attempts**: student and quiz references, answer counts, marks, percentage, grade, and attempt time. A unique constraint allows only one attempt per student per quiz.

On an existing database, startup checks `PRAGMA table_info(Users)`. If `full_name` is missing, the app adds it with `ALTER TABLE` and fills the three known demonstration names. This migration leaves user IDs, usernames, password hashes, roles, failed-login and lock fields, quizzes, questions, attempts, scores, grades, and timestamps intact. The ZIP intentionally does not contain a database file.

## Instructor-managed student enrollment

Sign in as `teacher` and choose **Manage Students** in the sidebar (or **Add student** on the instructor dashboard). Enter a full name, a 3–32 character username, and an initial password of at least eight characters. Usernames are normalized to lowercase; duplicate names are rejected. New accounts are always assigned the `student` role, and passwords are hashed before insertion.

The new student can sign in immediately with the username and initial password. They will see all published quizzes, start with no attempts, and appear in the instructor results table as **Not Attempted** for each published quiz. Their attempts are associated with their own database user ID.

## Quiz behavior

- Instructors create draft quizzes and add questions with four non-empty options. A quiz can be published after it has at least one question. Published questions are locked so stored results remain consistent.
- Students only see published quizzes and may submit each quiz once. A fully unanswered submission is rejected, while unanswered individual questions are allowed.
- Correct answer: +4 marks. Wrong answer: −1 mark. Unanswered: 0 marks. The final score is `max(correct × 4 − wrong, 0)`.
- Maximum marks are question count × 4. Percentage is calculated from final score. Grades use unrounded percentage: A at 80%+, B at 60%+, C at 40%+, otherwise Fail.
- The instructor performance table lists every student for every published quiz, including students who have not attempted it.

## Database care

The application does not reset an existing database. Keep `quiz_portal.db` in the project folder when upgrading so its records are migrated in place. The migration only adds the missing full-name field and updates the known demonstration names. Do not delete the database if you need to retain quiz or attempt history.
