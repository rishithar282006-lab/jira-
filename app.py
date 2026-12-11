import csv
import io
import json
import math
import os
import sqlite3
from datetime import datetime, timezone
from functools import wraps

from flask import (
    Flask,
    Response,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DEFAULT_DATABASE = os.path.join(BASE_DIR, "quiz_portal.db")
SAMPLE_QUIZ_TITLE = "5th Sem Software Engineering & Agile Fundamentals"
SAMPLE_QUESTIONS = [
    (
        "Which Agile framework organizes work into fixed-length iterations called sprints?",
        "Scrum",
        "Waterfall",
        "Spiral",
        "V-Model",
        "A",
        "Scrum teams work in time-boxed iterations known as sprints.",
    ),
    (
        "What is the primary responsibility of a Product Owner?",
        "Approve every line of code",
        "Maximize product value and order the backlog",
        "Assign daily tasks to each developer",
        "Manage the test environment",
        "B",
        "The Product Owner is accountable for maximizing product value and managing backlog order.",
    ),
    (
        "Which document contains the prioritized list of work for a Scrum product?",
        "Sprint retrospective",
        "Product backlog",
        "Burndown chart",
        "Definition of Done",
        "B",
        "The Product Backlog is the ordered, evolving list of work for the product.",
    ),
    (
        "In software engineering, what does a functional requirement describe?",
        "A system quality such as availability",
        "A service or behavior the system must provide",
        "The programming language to be used",
        "The project budget",
        "B",
        "Functional requirements describe system behavior, features, or services.",
    ),
    (
        "Which testing level checks interactions between integrated modules?",
        "Unit testing",
        "Integration testing",
        "Acceptance testing",
        "Static analysis",
        "B",
        "Integration testing verifies interfaces and interactions between components.",
    ),
    (
        "What does a Scrum retrospective primarily help the team do?",
        "Demonstrate the increment to stakeholders",
        "Plan the next release budget",
        "Inspect and improve its way of working",
        "Estimate all future project work",
        "C",
        "The retrospective identifies improvements to quality and effectiveness.",
    ),
    (
        "Which UML diagram is commonly used to show object interactions over time?",
        "Sequence diagram",
        "Deployment diagram",
        "Package diagram",
        "State machine diagram",
        "A",
        "A sequence diagram shows messages exchanged between participants over time.",
    ),
    (
        "What is the main purpose of version control?",
        "Automatically remove software defects",
        "Track and coordinate changes to files",
        "Replace all software testing",
        "Generate user requirements",
        "B",
        "Version control records change history and supports collaboration.",
    ),
    (
        "In Scrum, who is responsible for removing impediments and supporting Scrum effectiveness?",
        "Scrum Master",
        "Product Owner",
        "Customer",
        "Project sponsor",
        "A",
        "The Scrum Master supports the team and helps address impediments.",
    ),
    (
        "What does the Definition of Done provide?",
        "A shared standard for work to be considered complete",
        "A list of future product features",
        "A schedule for daily meetings",
        "A ranking of team members",
        "A",
        "The Definition of Done creates a shared understanding of the quality bar for completed work.",
    ),
]


def utc_now():
    return datetime.now(timezone.utc)


def timestamp(value=None):
    return (value or utc_now()).isoformat(timespec="microseconds")


def parse_timestamp(value):
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def connect_db():
    connection = sqlite3.connect(
        g.get("database_path", current_app_config_database()), timeout=10
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def current_app_config_database():
    from flask import current_app

    return current_app.config["DATABASE"]


def get_db():
    if "db" not in g:
        g.db = connect_db()
    return g.db


def close_db(_error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_db():
    database_path = current_app_config_database()
    os.makedirs(os.path.dirname(os.path.abspath(database_path)), exist_ok=True)
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            name TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('faculty', 'student')),
            usn TEXT UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS quizzes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            subject TEXT NOT NULL,
            duration_minutes INTEGER NOT NULL CHECK (duration_minutes > 0),
            created_by INTEGER NOT NULL REFERENCES users(id),
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
            question_text TEXT NOT NULL,
            option_a TEXT NOT NULL,
            option_b TEXT NOT NULL,
            option_c TEXT NOT NULL,
            option_d TEXT NOT NULL,
            correct_option TEXT NOT NULL CHECK (correct_option IN ('A', 'B', 'C', 'D')),
            explanation TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS quiz_assignments (
            quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
            student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            assigned_at TEXT NOT NULL,
            PRIMARY KEY (quiz_id, student_id)
        );
        CREATE TABLE IF NOT EXISTS exam_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL REFERENCES users(id),
            quiz_id INTEGER NOT NULL REFERENCES quizzes(id),
            started_at TEXT NOT NULL,
            submitted_at TEXT,
            status TEXT NOT NULL CHECK (status IN ('in_progress', 'submitted')),
            score INTEGER,
            answers_json TEXT NOT NULL DEFAULT '{}'
        );
        CREATE INDEX IF NOT EXISTS idx_attempt_student_quiz
            ON exam_attempts(student_id, quiz_id, id);
        """
    )

    if connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        faculty_id = connection.execute(
            """INSERT INTO users (email, name, role, usn, password_hash, created_at)
               VALUES (?, ?, 'faculty', NULL, ?, ?)""",
            (
                "faculty@bgscet.ac.in",
                "Prof. Pratyaksha S",
                generate_password_hash("faculty123"),
                timestamp(),
            ),
        ).lastrowid
        students = [
            ("rishitha@bgscet.ac.in", "Rishitha R", "1BG23CS001"),
            ("harini@bgscet.ac.in", "Harini S", "1BG23CS002"),
            ("revaa@bgscet.ac.in", "Revaa M", "1BG23CS003"),
        ]
        student_ids = []
        for email, name, usn in students:
            student_ids.append(
                connection.execute(
                    """INSERT INTO users
                       (email, name, role, usn, password_hash, created_at)
                       VALUES (?, ?, 'student', ?, ?, ?)""",
                    (
                        email,
                        name,
                        usn,
                        generate_password_hash("student123"),
                        timestamp(),
                    ),
                ).lastrowid
            )
        quiz_id = connection.execute(
            """INSERT INTO quizzes
               (title, subject, duration_minutes, created_by, is_active, created_at)
               VALUES (?, ?, 10, ?, 1, ?)""",
            (
                SAMPLE_QUIZ_TITLE,
                "Software Engineering & Agile",
                faculty_id,
                timestamp(),
            ),
        ).lastrowid
        connection.executemany(
            """INSERT INTO questions
               (quiz_id, question_text, option_a, option_b, option_c, option_d,
                correct_option, explanation)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            [(quiz_id,) + question for question in SAMPLE_QUESTIONS],
        )
        connection.executemany(
            """INSERT INTO quiz_assignments (quiz_id, student_id, assigned_at)
               VALUES (?, ?, ?)""",
            [(quiz_id, student_id, timestamp()) for student_id in student_ids],
        )
    connection.commit()
    connection.close()


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("QUIZ_SECRET_KEY", "local-development-key-change-me"),
        DATABASE=os.environ.get("QUIZ_DB_PATH", DEFAULT_DATABASE),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if test_config:
        app.config.update(test_config)
    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()

    @app.before_request
    def load_user():
        user_id = session.get("user_id")
        g.user = (
            get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if user_id
            else None
        )

    @app.context_processor
    def inject_user():
        return {"current_user": g.get("user")}

    def login_required(role=None):
        def decorator(view):
            @wraps(view)
            def wrapped(*args, **kwargs):
                if g.user is None:
                    return redirect(url_for("login", next=request.path))
                if role and g.user["role"] != role:
                    abort(403)
                return view(*args, **kwargs)

            return wrapped

        return decorator

    def get_quiz_or_404(quiz_id):
        quiz = get_db().execute(
            "SELECT * FROM quizzes WHERE id = ?", (quiz_id,)
        ).fetchone()
        if quiz is None:
            abort(404)
        return quiz

    def get_attempt_or_404(attempt_id):
        attempt = get_db().execute(
            "SELECT * FROM exam_attempts WHERE id = ?", (attempt_id,)
        ).fetchone()
        if attempt is None:
            abort(404)
        if g.user["role"] == "student" and attempt["student_id"] != g.user["id"]:
            abort(403)
        if g.user["role"] == "faculty":
            abort(403)
        return attempt

    def attempt_payload(attempt):
        try:
            payload = json.loads(attempt["answers_json"] or "{}")
        except (TypeError, json.JSONDecodeError):
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        answers = payload.get("answers", {})
        flagged = payload.get("flagged", [])
        return {
            "answers": answers if isinstance(answers, dict) else {},
            "flagged": flagged if isinstance(flagged, list) else [],
        }

    def score_attempt(attempt_id):
        db = get_db()
        attempt = db.execute(
            "SELECT * FROM exam_attempts WHERE id = ?", (attempt_id,)
        ).fetchone()
        if attempt is None:
            abort(404)
        if attempt["status"] == "submitted":
            return attempt
        quiz_questions = db.execute(
            "SELECT id, correct_option FROM questions WHERE quiz_id = ? ORDER BY id",
            (attempt["quiz_id"],),
        ).fetchall()
        answers = attempt_payload(attempt)["answers"]
        score = sum(
            1
            for question in quiz_questions
            if answers.get(str(question["id"])) == question["correct_option"]
        )
        db.execute(
            """UPDATE exam_attempts SET status = 'submitted', submitted_at = ?,
               score = ? WHERE id = ? AND status = 'in_progress'""",
            (timestamp(), score, attempt_id),
        )
        db.commit()
        return db.execute(
            "SELECT * FROM exam_attempts WHERE id = ?", (attempt_id,)
        ).fetchone()

    def remaining_seconds(attempt, quiz):
        elapsed = (utc_now() - parse_timestamp(attempt["started_at"])).total_seconds()
        return max(0, math.ceil(quiz["duration_minutes"] * 60 - elapsed))

    @app.route("/")
    def index():
        if g.user:
            return redirect(
                url_for(
                    "faculty_dashboard"
                    if g.user["role"] == "faculty"
                    else "student_dashboard"
                )
            )
        return redirect(url_for("login"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            identifier = request.form.get("identifier", "").strip()
            password = request.form.get("password", "")
            user = get_db().execute(
                "SELECT * FROM users WHERE email = ? COLLATE NOCASE OR usn = ? COLLATE NOCASE",
                (identifier, identifier),
            ).fetchone()
            if user and check_password_hash(user["password_hash"], password):
                session.clear()
                session["user_id"] = user["id"]
                destination = (
                    "faculty_dashboard"
                    if user["role"] == "faculty"
                    else "student_dashboard"
                )
                return redirect(url_for(destination))
            flash("Invalid email/USN or password.", "error")
        return render_template("login.html")

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/reset-password", methods=["GET", "POST"])
    def reset_password():
        if request.method == "POST":
            identifier = request.form.get("identifier", "").strip()
            new_password = request.form.get("new_password", "")
            if len(new_password) < 8:
                flash("Choose a password with at least 8 characters.", "error")
            else:
                user = get_db().execute(
                    "SELECT id FROM users WHERE email = ? COLLATE NOCASE OR usn = ? COLLATE NOCASE",
                    (identifier, identifier),
                ).fetchone()
                if user:
                    get_db().execute(
                        "UPDATE users SET password_hash = ? WHERE id = ?",
                        (generate_password_hash(new_password), user["id"]),
                    )
                    get_db().commit()
                flash(
                    "If the account exists, its password has been updated. You can now sign in.",
                    "success",
                )
                return redirect(url_for("login"))
        return render_template("reset_password.html")

    @app.route("/faculty")
    @login_required("faculty")
    def faculty_dashboard():
        db = get_db()
        quiz_rows = db.execute(
            """SELECT q.*,
               (SELECT COUNT(*) FROM questions qu WHERE qu.quiz_id = q.id)
                   AS question_count,
               (SELECT COUNT(*) FROM exam_attempts a
                WHERE a.quiz_id = q.id AND a.status = 'submitted')
                   AS submission_count,
               (SELECT ROUND(AVG(100.0 * a.score /
                   NULLIF((SELECT COUNT(*) FROM questions qu WHERE qu.quiz_id = q.id), 0)), 1)
                FROM exam_attempts a
                WHERE a.quiz_id = q.id AND a.status = 'submitted')
                   AS average_percentage
               FROM quizzes q ORDER BY q.created_at DESC"""
        ).fetchall()
        kpis = db.execute(
            """SELECT
               (SELECT COUNT(*) FROM quizzes) AS total_quizzes,
               (SELECT COUNT(*) FROM quizzes WHERE is_active = 1) AS active_quizzes,
               COUNT(a.id) AS total_submissions,
               ROUND(AVG(100.0 * a.score / NULLIF(question_counts.total_questions, 0)), 1)
                   AS class_average
               FROM exam_attempts a
               JOIN (
                   SELECT quiz_id, COUNT(*) AS total_questions
                   FROM questions GROUP BY quiz_id
               ) question_counts ON question_counts.quiz_id = a.quiz_id
               WHERE a.status = 'submitted'"""
        ).fetchone()
        recent_submissions = db.execute(
            """SELECT a.id AS attempt_id, a.score, a.submitted_at,
               u.name AS student_name, u.usn, q.id AS quiz_id, q.title AS quiz_title,
               (SELECT COUNT(*) FROM questions qu WHERE qu.quiz_id = q.id)
                   AS total_questions
               FROM exam_attempts a
               JOIN users u ON u.id = a.student_id
               JOIN quizzes q ON q.id = a.quiz_id
               WHERE a.status = 'submitted'
               ORDER BY a.submitted_at DESC LIMIT 5"""
        ).fetchall()
        return render_template(
            "faculty_dashboard.html",
            quizzes=quiz_rows,
            kpis=kpis,
            recent_submissions=recent_submissions,
        )

    @app.route("/faculty/quizzes/<int:quiz_id>/toggle-active", methods=["POST"])
    @login_required("faculty")
    def toggle_quiz_active(quiz_id):
        quiz = get_quiz_or_404(quiz_id)
        get_db().execute(
            "UPDATE quizzes SET is_active = ? WHERE id = ?",
            (0 if quiz["is_active"] else 1, quiz_id),
        )
        get_db().commit()
        flash(
            "Quiz is now {}.".format("active" if not quiz["is_active"] else "closed"),
            "success",
        )
        return redirect(url_for("faculty_dashboard"))

    @app.route("/faculty/quizzes/new", methods=["GET", "POST"])
    @login_required("faculty")
    def create_quiz():
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            subject = request.form.get("subject", "").strip()
            duration_text = request.form.get("duration_minutes", "").strip()
            try:
                duration = int(duration_text)
            except ValueError:
                duration = 0
            question_texts = request.form.getlist("question_text")
            option_lists = [
                request.form.getlist("option_a"),
                request.form.getlist("option_b"),
                request.form.getlist("option_c"),
                request.form.getlist("option_d"),
                request.form.getlist("correct_option"),
                request.form.getlist("explanation"),
            ]
            questions = []
            for index, text in enumerate(question_texts):
                values = [
                    options[index] if index < len(options) else ""
                    for options in option_lists
                ]
                if not text.strip() and not any(value.strip() for value in values):
                    continue
                questions.append((text.strip(),) + tuple(value.strip() for value in values))
            valid_questions = all(
                question[0]
                and all(question[index] for index in range(1, 5))
                and question[5] in {"A", "B", "C", "D"}
                for question in questions
            )
            if not title or not subject or not 1 <= duration <= 600:
                flash("Enter a title, subject, and duration from 1 to 600 minutes.", "error")
            elif not questions or not valid_questions:
                flash("Add at least one complete MCQ with a correct answer.", "error")
            else:
                db = get_db()
                cursor = db.execute(
                    """INSERT INTO quizzes
                       (title, subject, duration_minutes, created_by, is_active, created_at)
                       VALUES (?, ?, ?, ?, 1, ?)""",
                    (title, subject, duration, g.user["id"], timestamp()),
                )
                quiz_id = cursor.lastrowid
                db.executemany(
                    """INSERT INTO questions
                       (quiz_id, question_text, option_a, option_b, option_c, option_d,
                        correct_option, explanation)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    [(quiz_id,) + question for question in questions],
                )
                student_ids = db.execute(
                    "SELECT id FROM users WHERE role = 'student'"
                ).fetchall()
                db.executemany(
                    """INSERT INTO quiz_assignments (quiz_id, student_id, assigned_at)
                       VALUES (?, ?, ?)""",
                    [(quiz_id, row["id"], timestamp()) for row in student_ids],
                )
                db.commit()
                flash("Quiz created and assigned to the student roster.", "success")
                return redirect(url_for("faculty_dashboard"))
        return render_template("create_quiz.html")

    @app.route("/faculty/quizzes/<int:quiz_id>/questions/new", methods=["GET", "POST"])
    @login_required("faculty")
    def add_quiz_questions(quiz_id):
        quiz = get_quiz_or_404(quiz_id)
        if request.method == "POST":
            question_texts = request.form.getlist("question_text")
            option_lists = [
                request.form.getlist("option_a"),
                request.form.getlist("option_b"),
                request.form.getlist("option_c"),
                request.form.getlist("option_d"),
                request.form.getlist("correct_option"),
                request.form.getlist("explanation"),
            ]
            questions = []
            for index, text in enumerate(question_texts):
                values = [
                    options[index] if index < len(options) else ""
                    for options in option_lists
                ]
                if not text.strip() and not any(value.strip() for value in values):
                    continue
                questions.append(
                    (text.strip(),) + tuple(value.strip() for value in values)
                )
            valid_questions = all(
                question[0]
                and all(question[index] for index in range(1, 5))
                and question[5] in {"A", "B", "C", "D"}
                for question in questions
            )
            if not questions or not valid_questions:
                flash("Add at least one complete MCQ with a correct answer.", "error")
            else:
                get_db().executemany(
                    """INSERT INTO questions
                       (quiz_id, question_text, option_a, option_b, option_c, option_d,
                        correct_option, explanation)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    [(quiz_id,) + question for question in questions],
                )
                get_db().commit()
                flash("Questions added to the quiz.", "success")
                return redirect(url_for("faculty_dashboard"))
        return render_template("create_quiz.html", quiz=quiz)

    @app.route("/faculty/roster", methods=["GET", "POST"])
    @login_required("faculty")
    def manage_roster():
        db = get_db()
        if request.method == "POST":
            new_name = request.form.get("student_name", "").strip()
            new_email = request.form.get("student_email", "").strip()
            new_usn = request.form.get("student_usn", "").strip()
            new_password = request.form.get("student_password", "")
            if any((new_name, new_email, new_usn, new_password)):
                if not all((new_name, new_email, new_usn)) or len(new_password) < 8:
                    flash("Provide name, email, USN, and a password of at least 8 characters.", "error")
                    return redirect(url_for("manage_roster"))
                try:
                    db.execute(
                        """INSERT INTO users
                           (email, name, role, usn, password_hash, created_at)
                           VALUES (?, ?, 'student', ?, ?, ?)""",
                        (
                            new_email,
                            new_name,
                            new_usn,
                            generate_password_hash(new_password),
                            timestamp(),
                        ),
                    )
                    db.commit()
                    flash("Student added to the roster.", "success")
                except sqlite3.IntegrityError:
                    db.rollback()
                    flash("That email or USN is already in use.", "error")
                return redirect(url_for("manage_roster"))
            quizzes = db.execute("SELECT id FROM quizzes").fetchall()
            for quiz in quizzes:
                selected = set(request.form.getlist("quiz_" + str(quiz["id"])))
                students = db.execute(
                    "SELECT id FROM users WHERE role = 'student'"
                ).fetchall()
                for student in students:
                    if str(student["id"]) in selected:
                        db.execute(
                            """INSERT OR IGNORE INTO quiz_assignments
                               (quiz_id, student_id, assigned_at) VALUES (?, ?, ?)""",
                            (quiz["id"], student["id"], timestamp()),
                        )
                    else:
                        db.execute(
                            "DELETE FROM quiz_assignments WHERE quiz_id = ? AND student_id = ?",
                            (quiz["id"], student["id"]),
                        )
            db.commit()
            flash("Quiz access permissions saved.", "success")
            return redirect(url_for("manage_roster"))
        students = db.execute(
            "SELECT id, name, email, usn, created_at FROM users WHERE role = 'student' ORDER BY name"
        ).fetchall()
        quizzes = db.execute(
            "SELECT id, title FROM quizzes ORDER BY created_at DESC"
        ).fetchall()
        assignment_rows = db.execute(
            "SELECT quiz_id, student_id FROM quiz_assignments"
        ).fetchall()
        assignments = {(row["quiz_id"], row["student_id"]) for row in assignment_rows}
        return render_template(
            "manage_roster.html",
            students=students,
            quizzes=quizzes,
            assignments=assignments,
        )

    @app.route("/faculty/quizzes/<int:quiz_id>/report")
    @login_required("faculty")
    def quiz_report(quiz_id):
        quiz = get_quiz_or_404(quiz_id)
        db = get_db()
        results = db.execute(
            """SELECT a.*, u.name AS student_name, u.email, u.usn
               FROM exam_attempts a JOIN users u ON u.id = a.student_id
               WHERE a.quiz_id = ? AND a.status = 'submitted'
               ORDER BY a.submitted_at DESC""",
            (quiz_id,),
        ).fetchall()
        scores = [row["score"] or 0 for row in results]
        questions = db.execute(
            "SELECT id, question_text, correct_option FROM questions WHERE quiz_id = ? ORDER BY id",
            (quiz_id,),
        ).fetchall()
        accuracy = []
        for question in questions:
            answered_correctly = 0
            for result in results:
                answer = attempt_payload(result)["answers"].get(str(question["id"]))
                if answer == question["correct_option"]:
                    answered_correctly += 1
            accuracy.append(
                {
                    "question": question["question_text"],
                    "correct": answered_correctly,
                    "attempts": len(results),
                    "percentage": round(100 * answered_correctly / len(results), 1)
                    if results
                    else 0,
                }
            )
        return render_template(
            "quiz_report.html",
            quiz=quiz,
            results=results,
            average=round(sum(scores) / len(scores), 2) if scores else 0,
            highest=max(scores) if scores else 0,
            lowest=min(scores) if scores else 0,
            accuracy=accuracy,
            question_count=len(questions),
        )

    @app.route("/faculty/quizzes/<int:quiz_id>/export.csv")
    @login_required("faculty")
    def export_results(quiz_id):
        quiz = get_quiz_or_404(quiz_id)
        rows = get_db().execute(
            """SELECT u.usn, u.name, u.email, q.title, a.score, a.submitted_at,
               (SELECT COUNT(*) FROM questions WHERE quiz_id = q.id) AS total_questions
               FROM exam_attempts a JOIN users u ON u.id = a.student_id
               JOIN quizzes q ON q.id = a.quiz_id
               WHERE a.quiz_id = ? AND a.status = 'submitted'
               ORDER BY a.submitted_at""",
            (quiz_id,),
        ).fetchall()
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(
            [
                "Student USN",
                "Student Name",
                "Email",
                "Quiz Title",
                "Score",
                "Total Questions",
                "Percentage",
                "Submitted Timestamp",
            ]
        )
        for row in rows:
            total = row["total_questions"]
            score = row["score"] or 0
            writer.writerow(
                [
                    row["usn"],
                    row["name"],
                    row["email"],
                    row["title"],
                    score,
                    total,
                    round(100 * score / total, 2) if total else 0,
                    row["submitted_at"],
                ]
            )
        filename = "quiz-{}-results.csv".format(quiz["id"])
        return Response(
            output.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename={}".format(filename)},
        )

    @app.route("/student")
    @login_required("student")
    def student_dashboard():
        db = get_db()
        student_attempts = db.execute(
            """SELECT a.id, a.started_at, q.duration_minutes
               FROM exam_attempts a JOIN quizzes q ON q.id = a.quiz_id
               WHERE a.student_id = ? AND a.status = 'in_progress'""",
            (g.user["id"],),
        ).fetchall()
        for attempt in student_attempts:
            elapsed = (
                utc_now() - parse_timestamp(attempt["started_at"])
            ).total_seconds()
            if math.ceil(attempt["duration_minutes"] * 60 - elapsed) <= 0:
                score_attempt(attempt["id"])

        quiz_rows = db.execute(
            """SELECT q.*,
               (SELECT COUNT(*) FROM questions qu WHERE qu.quiz_id = q.id)
                   AS question_count,
               a.id AS attempt_id, a.status AS attempt_status, a.score,
               a.started_at
               FROM quiz_assignments qa
               JOIN quizzes q ON q.id = qa.quiz_id
               LEFT JOIN exam_attempts a ON a.id = (
                   SELECT latest.id FROM exam_attempts latest
                   WHERE latest.quiz_id = q.id AND latest.student_id = qa.student_id
                   ORDER BY latest.id DESC LIMIT 1
               )
               WHERE qa.student_id = ? AND q.is_active = 1
               ORDER BY q.created_at DESC""",
            (g.user["id"],),
        ).fetchall()
        quizzes = [dict(quiz) for quiz in quiz_rows]
        history = db.execute(
            """SELECT a.id AS attempt_id, a.score, a.submitted_at,
               q.title AS quiz_title, q.subject,
               (SELECT COUNT(*) FROM questions qu WHERE qu.quiz_id = q.id)
                   AS total_questions
               FROM exam_attempts a
               JOIN quizzes q ON q.id = a.quiz_id
               WHERE a.student_id = ? AND a.status = 'submitted'
               ORDER BY a.submitted_at DESC""",
            (g.user["id"],),
        ).fetchall()
        for quiz in quizzes:
            if quiz["attempt_status"] == "in_progress":
                elapsed = (
                    utc_now() - parse_timestamp(quiz["started_at"])
                ).total_seconds()
                seconds = max(
                    0, math.ceil(quiz["duration_minutes"] * 60 - elapsed)
                )
                quiz["remaining_seconds"] = seconds
                quiz["remaining_display"] = "{:02d}:{:02d}".format(
                    seconds // 60, seconds % 60
                )
        percentages = [
            100 * (attempt["score"] or 0) / attempt["total_questions"]
            for attempt in history
            if attempt["total_questions"]
        ]
        completed_count = len(history)
        kpis = {
            "assigned": len(quizzes),
            "pending": sum(
                1 for quiz in quizzes if quiz["attempt_status"] != "submitted"
            ),
            "completed": completed_count,
            "average_percentage": round(sum(percentages) / len(percentages), 1)
            if percentages
            else 0,
        }
        return render_template(
            "student_dashboard.html",
            quizzes=quizzes,
            history=history,
            kpis=kpis,
        )

    @app.route("/student/quizzes/<int:quiz_id>/exam")
    @login_required("student")
    def take_exam(quiz_id):
        quiz = get_quiz_or_404(quiz_id)
        access = get_db().execute(
            "SELECT 1 FROM quiz_assignments WHERE quiz_id = ? AND student_id = ?",
            (quiz_id, g.user["id"]),
        ).fetchone()
        if not access or not quiz["is_active"]:
            abort(403)
        db = get_db()
        attempt = db.execute(
            """SELECT * FROM exam_attempts WHERE quiz_id = ? AND student_id = ?
               ORDER BY id DESC LIMIT 1""",
            (quiz_id, g.user["id"]),
        ).fetchone()
        if attempt and attempt["status"] == "submitted":
            return redirect(url_for("scorecard", attempt_id=attempt["id"]))
        if attempt is None:
            cursor = db.execute(
                """INSERT INTO exam_attempts
                   (student_id, quiz_id, started_at, status, score, answers_json)
                   VALUES (?, ?, ?, 'in_progress', NULL, ?)""",
                (g.user["id"], quiz_id, timestamp(), json.dumps({"answers": {}, "flagged": []})),
            )
            db.commit()
            attempt = db.execute(
                "SELECT * FROM exam_attempts WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
        remaining = remaining_seconds(attempt, quiz)
        if remaining <= 0:
            score_attempt(attempt["id"])
            return redirect(url_for("scorecard", attempt_id=attempt["id"]))
        questions = db.execute(
            """SELECT id, question_text, option_a, option_b, option_c, option_d
               FROM questions WHERE quiz_id = ? ORDER BY id""",
            (quiz_id,),
        ).fetchall()
        saved = attempt_payload(attempt)
        return render_template(
            "take_exam.html",
            quiz=quiz,
            questions=questions,
            attempt=attempt,
            answers=saved["answers"],
            flagged=saved["flagged"],
            remaining_seconds=remaining,
        )

    @app.route("/student/attempts/<int:attempt_id>/save", methods=["POST"])
    @login_required("student")
    def save_attempt(attempt_id):
        attempt = get_attempt_or_404(attempt_id)
        if attempt["status"] == "submitted":
            return jsonify({"status": "submitted"}), 409
        quiz = get_quiz_or_404(attempt["quiz_id"])
        if remaining_seconds(attempt, quiz) <= 0:
            submitted = score_attempt(attempt_id)
            return jsonify(
                {"status": "submitted", "score_url": url_for("scorecard", attempt_id=submitted["id"])}
            )
        payload = request.get_json(silent=True) or {}
        if not isinstance(payload, dict):
            return jsonify({"error": "Invalid answer payload."}), 400
        answers = payload.get("answers", {})
        flagged = payload.get("flagged", [])
        if not isinstance(answers, dict) or not isinstance(flagged, list):
            return jsonify({"error": "Invalid answer payload."}), 400
        question_ids = {
            str(row["id"])
            for row in get_db().execute(
                "SELECT id FROM questions WHERE quiz_id = ?", (attempt["quiz_id"],)
            )
        }
        clean_answers = {
            str(question_id): option
            for question_id, option in answers.items()
            if str(question_id) in question_ids
            and isinstance(option, str)
            and option in {"A", "B", "C", "D"}
        }
        clean_flagged = sorted(
            {str(question_id) for question_id in flagged if str(question_id) in question_ids}
        )
        get_db().execute(
            "UPDATE exam_attempts SET answers_json = ? WHERE id = ? AND status = 'in_progress'",
            (json.dumps({"answers": clean_answers, "flagged": clean_flagged}), attempt_id),
        )
        get_db().commit()
        return jsonify({"status": "saved"})

    @app.route("/student/attempts/<int:attempt_id>/submit", methods=["POST"])
    @login_required("student")
    def submit_attempt(attempt_id):
        attempt = get_attempt_or_404(attempt_id)
        if attempt["status"] == "submitted":
            return redirect(url_for("scorecard", attempt_id=attempt_id))
        quiz = get_quiz_or_404(attempt["quiz_id"])
        if remaining_seconds(attempt, quiz) <= 0:
            result = score_attempt(attempt_id)
            return redirect(url_for("scorecard", attempt_id=result["id"]))
        payload = request.get_json(silent=True) if request.is_json else None
        if payload is not None:
            if not isinstance(payload, dict):
                return jsonify({"error": "Invalid answer payload."}), 400
            request_payload = payload
            answers = request_payload.get("answers", {})
            flagged = request_payload.get("flagged", [])
            if not isinstance(answers, dict) or not isinstance(flagged, list):
                return jsonify({"error": "Invalid answer payload."}), 400
            question_ids = {
                str(row["id"])
                for row in get_db().execute(
                    "SELECT id FROM questions WHERE quiz_id = ?", (attempt["quiz_id"],)
                )
            }
            clean_answers = {
                str(question_id): option
                for question_id, option in answers.items()
                if str(question_id) in question_ids
                and isinstance(option, str)
                and option in {"A", "B", "C", "D"}
            }
            clean_flagged = sorted(
                {str(question_id) for question_id in flagged if str(question_id) in question_ids}
            )
            get_db().execute(
                "UPDATE exam_attempts SET answers_json = ? WHERE id = ?",
                (json.dumps({"answers": clean_answers, "flagged": clean_flagged}), attempt_id),
            )
            get_db().commit()
        result = score_attempt(attempt_id)
        if request.is_json:
            return jsonify(
                {"status": "submitted", "score_url": url_for("scorecard", attempt_id=result["id"])}
            )
        return redirect(url_for("scorecard", attempt_id=result["id"]))

    @app.route("/student/attempts/<int:attempt_id>/score")
    @login_required("student")
    def scorecard(attempt_id):
        attempt = get_attempt_or_404(attempt_id)
        if attempt["status"] != "submitted":
            return redirect(url_for("take_exam", quiz_id=attempt["quiz_id"]))
        quiz = get_quiz_or_404(attempt["quiz_id"])
        questions = get_db().execute(
            "SELECT * FROM questions WHERE quiz_id = ? ORDER BY id", (quiz["id"],)
        ).fetchall()
        answers = attempt_payload(attempt)["answers"]
        return render_template(
            "scorecard.html",
            quiz=quiz,
            attempt=attempt,
            questions=questions,
            answers=answers,
            percentage=round(100 * (attempt["score"] or 0) / len(questions), 1)
            if questions
            else 0,
        )

    return app


from flask import current_app

app = create_app()


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
