"""A small, beginner-friendly online quiz portal built with Flask and sqlite3."""

from datetime import datetime, timedelta
from functools import wraps
import os
import re
import sqlite3

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE = os.path.join(BASE_DIR, "quiz_portal.db")
app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("QUIZ_PORTAL_SECRET", "local-demo-secret-change-before-deployment")
app.config["DATABASE"] = DATABASE


def get_db():
    """Open a database connection with rows addressable by column name."""
    connection = sqlite3.connect(app.config["DATABASE"])
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database():
    """Create tables and insert demonstration data only into a new database."""
    db = get_db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS Users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('student', 'teacher')),
            failed_attempts INTEGER NOT NULL DEFAULT 0,
            locked_until TEXT
        );
        CREATE TABLE IF NOT EXISTS Quizzes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft', 'published')),
            created_by INTEGER NOT NULL REFERENCES Users(id),
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS Questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quiz_id INTEGER NOT NULL REFERENCES Quizzes(id) ON DELETE CASCADE,
            question_text TEXT NOT NULL,
            option_a TEXT NOT NULL,
            option_b TEXT NOT NULL,
            option_c TEXT NOT NULL,
            option_d TEXT NOT NULL,
            correct_option TEXT NOT NULL CHECK(correct_option IN ('a', 'b', 'c', 'd'))
        );
        CREATE TABLE IF NOT EXISTS Attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL REFERENCES Users(id),
            quiz_id INTEGER NOT NULL REFERENCES Quizzes(id),
            correct_answers INTEGER NOT NULL,
            wrong_answers INTEGER NOT NULL,
            unanswered_questions INTEGER NOT NULL,
            score INTEGER NOT NULL,
            total_marks INTEGER NOT NULL,
            percentage REAL NOT NULL,
            grade TEXT NOT NULL,
            attempted_at TEXT NOT NULL,
            UNIQUE(student_id, quiz_id)
        );
    """)
    # Older databases do not have full_name. Add only that column, then fill
    # the known demonstration identities without changing any existing records.
    user_columns = {row["name"] for row in db.execute("PRAGMA table_info(Users)")}
    if "full_name" not in user_columns:
        db.execute("ALTER TABLE Users ADD COLUMN full_name TEXT")
    demo_names = {
        "teacher": "Ananya Sharma",
        "student1": "Aarav Mehta",
        "student2": "Riya Patel",
    }
    for username, full_name in demo_names.items():
        db.execute("UPDATE Users SET full_name = ? WHERE username = ?", (full_name, username))

    count = db.execute("SELECT COUNT(*) FROM Users").fetchone()[0]
    if count == 0:
        accounts = [
            ("Ananya Sharma", "teacher", "Teacher@123", "teacher"),
            ("Aarav Mehta", "student1", "Student@123", "student"),
            ("Riya Patel", "student2", "Student@123", "student"),
        ]
        for full_name, username, password, role in accounts:
            db.execute("INSERT INTO Users(full_name, username, password_hash, role) VALUES (?, ?, ?, ?)",
                       (full_name, username, generate_password_hash(password), role))
        teacher_id = db.execute("SELECT id FROM Users WHERE username = ?", ("teacher",)).fetchone()[0]
        demos = [
            ("Python Basics", "Core Python concepts, syntax, and everyday programming.", [
                ("Which keyword defines a function in Python?", "func", "def", "function", "lambda", "b"),
                ("Which type is immutable?", "list", "dict", "set", "tuple", "d"),
                ("What does len([2, 4, 6]) return?", "2", "3", "4", "6", "b"),
                ("Which symbol begins a comment?", "//", "<!--", "#", "**", "c"),
                ("Which method adds one item to a list?", "append()", "add()", "push()", "inserted()", "a"),
            ]),
            ("Flask Fundamentals", "Understand routes, requests, templates, and responses.", [
                ("Which Python package provides Flask?", "flask", "django", "pyramid", "bottle", "a"),
                ("Which decorator commonly registers a Flask route?", "@app.path", "@app.route", "@route", "@flask.url", "b"),
                ("Which function renders a Jinja template?", "render_page()", "template()", "render_template()", "show_html()", "c"),
                ("Where is request form data available?", "request.form", "request.body", "request.data.form", "form.request", "a"),
                ("Which object stores per-user session data?", "g", "current_app", "session", "flash", "c"),
            ]),
        ]
        now = datetime.now().isoformat(timespec="seconds")
        for title, description, questions in demos:
            cursor = db.execute("INSERT INTO Quizzes(title, description, status, created_by, created_at) VALUES (?, ?, 'published', ?, ?)",
                                (title, description, teacher_id, now))
            quiz_id = cursor.lastrowid
            db.executemany("""INSERT INTO Questions(quiz_id, question_text, option_a, option_b,
                option_c, option_d, correct_option) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [(quiz_id, *question) for question in questions])
    db.commit()
    db.close()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def role_required(role):
    """Require both a valid login and the requested role."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                flash("Please log in to continue.", "error")
                return redirect(url_for("login"))
            if session.get("role") != role:
                flash("You do not have permission to view that page.", "error")
                return redirect(url_for("dashboard"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


def grade_for(percentage):
    """Assign a grade using the unrounded percentage."""
    if percentage >= 80:
        return "A"
    if percentage >= 60:
        return "B"
    if percentage >= 40:
        return "C"
    return "Fail"


@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        db = get_db()
        user = db.execute("SELECT * FROM Users WHERE username = ?", (username,)).fetchone()
        if not user:
            db.close()
            flash("Incorrect username or password.", "error")
            return render_template("login.html")
        now = datetime.now()
        if user["locked_until"]:
            locked_until = datetime.fromisoformat(user["locked_until"])
            if now < locked_until:
                minutes = max(1, int((locked_until - now).total_seconds() // 60) + 1)
                db.close()
                flash(f"This account is temporarily locked. Try again in about {minutes} minute(s).", "error")
                return render_template("login.html")
            db.execute("UPDATE Users SET failed_attempts = 0, locked_until = NULL WHERE id = ?", (user["id"],))
        if check_password_hash(user["password_hash"], password):
            db.execute("UPDATE Users SET failed_attempts = 0, locked_until = NULL WHERE id = ?", (user["id"],))
            db.commit()
            db.close()
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["full_name"] = user["full_name"] or user["username"]
            session["role"] = user["role"]
            return redirect(url_for("dashboard"))
        attempts = (user["failed_attempts"] if not user["locked_until"] or now < datetime.fromisoformat(user["locked_until"]) else 0) + 1
        locked_until = (now + timedelta(minutes=15)).isoformat(timespec="seconds") if attempts >= 3 else None
        db.execute("UPDATE Users SET failed_attempts = ?, locked_until = ? WHERE id = ?",
                   (attempts, locked_until, user["id"]))
        db.commit()
        db.close()
        if locked_until:
            flash("Too many incorrect attempts. This account is locked for 15 minutes.", "error")
        else:
            flash("Incorrect username or password.", "error")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    return redirect(url_for("teacher_dashboard" if session["role"] == "teacher" else "student_dashboard"))


@app.route("/student")
@role_required("student")
def student_dashboard():
    db = get_db()
    quizzes = db.execute("""SELECT q.id, q.title, q.description, COUNT(que.id) AS question_count,
        a.id AS attempt_id FROM Quizzes q LEFT JOIN Questions que ON que.quiz_id = q.id
        LEFT JOIN Attempts a ON a.quiz_id = q.id AND a.student_id = ?
        WHERE q.status = 'published' GROUP BY q.id ORDER BY q.id DESC""", (session["user_id"],)).fetchall()
    attempts = db.execute("""SELECT a.*, q.title FROM Attempts a JOIN Quizzes q ON q.id = a.quiz_id
        WHERE a.student_id = ? ORDER BY a.attempted_at DESC""", (session["user_id"],)).fetchall()
    db.close()
    total = len(quizzes)
    return render_template("student_dashboard.html", quizzes=quizzes, attempts=attempts,
                           total=total, attempted=len(attempts), remaining=total-len(attempts))


@app.route("/quiz/<int:quiz_id>", methods=["GET", "POST"])
@role_required("student")
def take_quiz(quiz_id):
    db = get_db()
    quiz = db.execute("SELECT * FROM Quizzes WHERE id = ? AND status = 'published'", (quiz_id,)).fetchone()
    if not quiz:
        db.close()
        abort(404)
    prior = db.execute("SELECT id FROM Attempts WHERE student_id = ? AND quiz_id = ?",
                       (session["user_id"], quiz_id)).fetchone()
    if prior:
        db.close()
        flash("You have already attempted this quiz.", "error")
        return redirect(url_for("student_dashboard"))
    questions = db.execute("SELECT id, question_text, option_a, option_b, option_c, option_d FROM Questions WHERE quiz_id = ? ORDER BY id",
                           (quiz_id,)).fetchall()
    if request.method == "POST":
        question_ids = {str(q["id"]) for q in questions}
        answers = {key: value.lower() for key, value in request.form.items() if key in question_ids and value.lower() in {"a", "b", "c", "d"}}
        if not answers:
            db.close()
            flash("Answer at least one question before submitting.", "error")
            return render_template("take_quiz.html", quiz=quiz, questions=questions)
        correct = wrong = 0
        for question in questions:
            answer = answers.get(str(question["id"]))
            if answer is None:
                continue
            result = db.execute("SELECT correct_option FROM Questions WHERE id = ?", (question["id"],)).fetchone()
            if answer == result["correct_option"]:
                correct += 1
            else:
                wrong += 1
        unanswered = len(questions) - correct - wrong
        total_marks = len(questions) * 4
        score = max((correct * 4) - wrong, 0)
        percentage = (score / total_marks * 100) if total_marks else 0
        try:
            cursor = db.execute("""INSERT INTO Attempts(student_id, quiz_id, correct_answers, wrong_answers,
                unanswered_questions, score, total_marks, percentage, grade, attempted_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (session["user_id"], quiz_id, correct, wrong, unanswered, score, total_marks,
                 percentage, grade_for(percentage), datetime.now().isoformat(timespec="seconds")))
            db.commit()
            attempt_id = cursor.lastrowid
        except sqlite3.IntegrityError:
            db.rollback()
            db.close()
            flash("This quiz has already been submitted.", "error")
            return redirect(url_for("student_dashboard"))
        db.close()
        return redirect(url_for("result", attempt_id=attempt_id))
    db.close()
    return render_template("take_quiz.html", quiz=quiz, questions=questions)


@app.route("/result/<int:attempt_id>")
@role_required("student")
def result(attempt_id):
    db = get_db()
    attempt = db.execute("""SELECT a.*, q.title FROM Attempts a JOIN Quizzes q ON q.id = a.quiz_id
        WHERE a.id = ? AND a.student_id = ?""", (attempt_id, session["user_id"])).fetchone()
    db.close()
    if not attempt:
        abort(404)
    return render_template("result.html", attempt=attempt)


@app.route("/teacher")
@role_required("teacher")
def teacher_dashboard():
    db = get_db()
    students = db.execute("SELECT COUNT(*) FROM Users WHERE role = 'student'").fetchone()[0]
    total_quizzes = db.execute("SELECT COUNT(*) FROM Quizzes").fetchone()[0]
    total_attempts = db.execute("SELECT COUNT(*) FROM Attempts").fetchone()[0]
    published = db.execute("SELECT COUNT(*) FROM Quizzes WHERE status = 'published'").fetchone()[0]
    quizzes = db.execute("""SELECT q.*, COUNT(DISTINCT qu.id) AS question_count,
        COUNT(DISTINCT a.id) AS attempt_count FROM Quizzes q
        LEFT JOIN Questions qu ON qu.quiz_id = q.id LEFT JOIN Attempts a ON a.quiz_id = q.id
        GROUP BY q.id ORDER BY q.id DESC""").fetchall()
    performance = db.execute("""SELECT u.full_name, u.username, q.title, a.id AS attempt_id, a.score,
        a.total_marks, a.percentage, a.grade, a.attempted_at FROM Users u
        CROSS JOIN Quizzes q LEFT JOIN Attempts a ON a.student_id = u.id AND a.quiz_id = q.id
        WHERE u.role = 'student' AND q.status = 'published' ORDER BY q.title, u.username""").fetchall()
    db.close()
    return render_template("teacher_dashboard.html", students=students, total_quizzes=total_quizzes,
                           total_attempts=total_attempts, published=published, quizzes=quizzes,
                           performance=performance, full_name=session.get("full_name", session.get("username")))


@app.route("/teacher/students", methods=["GET", "POST"])
@role_required("teacher")
def manage_students():
    db = get_db()
    form_full_name = ""
    form_username = ""
    if request.method == "POST":
        form_full_name = request.form.get("full_name", "").strip()
        form_username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        errors = []
        if len(form_full_name) < 2 or len(form_full_name) > 100 or not any(char.isalpha() for char in form_full_name):
            errors.append("Enter a valid full name (2 to 100 characters).")
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,31}", form_username):
            errors.append("Username must be 3–32 characters and use lowercase letters, numbers, dots, underscores, or hyphens.")
        if len(password) < 8:
            errors.append("Initial password must be at least 8 characters long.")
        if form_username and db.execute("SELECT 1 FROM Users WHERE username = ?", (form_username,)).fetchone():
            errors.append("That username is already registered.")

        if errors:
            for message in errors:
                flash(message, "error")
        else:
            try:
                db.execute("""INSERT INTO Users(full_name, username, password_hash, role)
                    VALUES (?, ?, ?, 'student')""",
                    (form_full_name, form_username, generate_password_hash(password)))
                db.commit()
                db.close()
                flash(f"Student account created for {form_full_name}.", "success")
                return redirect(url_for("manage_students"))
            except sqlite3.IntegrityError:
                db.rollback()
                flash("That username is already registered. Choose another username.", "error")

    students = db.execute("""SELECT full_name, username, role FROM Users
        WHERE role = 'student' ORDER BY full_name COLLATE NOCASE, username""").fetchall()
    db.close()
    return render_template("manage_students.html", students=students,
                           form_full_name=form_full_name, form_username=form_username)


@app.route("/teacher/quizzes/new", methods=["GET", "POST"])
@role_required("teacher")
def manage_quiz():
    db = get_db()
    if request.method == "POST":
        action = request.form.get("action", "create")
        if action == "create":
            title = request.form.get("title", "").strip()
            description = request.form.get("description", "").strip()
            if not title:
                flash("Quiz title is required.", "error")
            else:
                cursor = db.execute("INSERT INTO Quizzes(title, description, status, created_by, created_at) VALUES (?, ?, 'draft', ?, ?)",
                                    (title, description, session["user_id"], datetime.now().isoformat(timespec="seconds")))
                db.commit()
                quiz_id = cursor.lastrowid
                db.close()
                flash("Draft quiz created. Add questions below.", "success")
                return redirect(url_for("edit_quiz", quiz_id=quiz_id))
        db.close()
        return render_template("manage_quiz.html", quiz=None, questions=[])
    db.close()
    return render_template("manage_quiz.html", quiz=None, questions=[])


@app.route("/teacher/quizzes/<int:quiz_id>", methods=["GET", "POST"])
@role_required("teacher")
def edit_quiz(quiz_id):
    db = get_db()
    quiz = db.execute("SELECT * FROM Quizzes WHERE id = ?", (quiz_id,)).fetchone()
    if not quiz:
        db.close()
        abort(404)
    if request.method == "POST":
        if quiz["status"] == "published":
            db.close()
            flash("Published quizzes are locked to protect recorded results.", "error")
            return redirect(url_for("teacher_dashboard"))
        action = request.form.get("action")
        if action == "add_question":
            fields = [request.form.get(k, "").strip() for k in ("question_text", "option_a", "option_b", "option_c", "option_d")]
            correct = request.form.get("correct_option", "").lower()
            if not all(fields) or correct not in {"a", "b", "c", "d"}:
                flash("Enter the question, all four options, and select the correct answer.", "error")
            else:
                db.execute("""INSERT INTO Questions(quiz_id, question_text, option_a, option_b, option_c,
                    option_d, correct_option) VALUES (?, ?, ?, ?, ?, ?, ?)""", (quiz_id, *fields, correct))
                db.commit()
                flash("Question added.", "success")
        elif action == "publish":
            count = db.execute("SELECT COUNT(*) FROM Questions WHERE quiz_id = ?", (quiz_id,)).fetchone()[0]
            if count < 1:
                flash("Add at least one question before publishing.", "error")
            else:
                db.execute("UPDATE Quizzes SET status = 'published' WHERE id = ?", (quiz_id,))
                db.commit()
                db.close()
                flash("Quiz published. Its questions are now locked.", "success")
                return redirect(url_for("teacher_dashboard"))
        elif action == "delete_question":
            qid = request.form.get("question_id", type=int)
            db.execute("DELETE FROM Questions WHERE id = ? AND quiz_id = ?", (qid, quiz_id))
            db.commit()
            flash("Question removed.", "success")
        quiz = db.execute("SELECT * FROM Quizzes WHERE id = ?", (quiz_id,)).fetchone()
    questions = db.execute("SELECT id, question_text, option_a, option_b, option_c, option_d FROM Questions WHERE quiz_id = ? ORDER BY id", (quiz_id,)).fetchall()
    db.close()
    return render_template("manage_quiz.html", quiz=quiz, questions=questions)


@app.errorhandler(404)
def not_found(_error):
    return render_template("base.html", error_message="The page or quiz you requested could not be found."), 404


initialize_database()


if __name__ == "__main__":
    app.run(debug=os.environ.get("QUIZ_PORTAL_DEBUG") == "1")
