import csv
import io
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from app import create_app


@pytest.fixture
def app(tmp_path):
    database = tmp_path / "quiz_portal_test.db"
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "DATABASE": str(database),
        }
    )


@pytest.fixture
def client(app):
    return app.test_client()


def sign_in(client, identifier, password):
    return client.post(
        "/login",
        data={"identifier": identifier, "password": password},
        follow_redirects=True,
    )


def database_connection(app):
    connection = sqlite3.connect(app.config["DATABASE"])
    connection.row_factory = sqlite3.Row
    return connection


def sample_quiz_id(app):
    with database_connection(app) as connection:
        return connection.execute(
            "SELECT id FROM quizzes ORDER BY id LIMIT 1"
        ).fetchone()["id"]


def student_id(app, usn="1BG23CS001"):
    with database_connection(app) as connection:
        return connection.execute(
            "SELECT id FROM users WHERE usn = ?", (usn,)
        ).fetchone()["id"]


def active_attempt(app, student="1BG23CS001"):
    with database_connection(app) as connection:
        return connection.execute(
            """SELECT * FROM exam_attempts WHERE student_id = ?
               ORDER BY id DESC LIMIT 1""",
            (student_id(app, student),),
        ).fetchone()


def test_scrum_8_faculty_secure_login_and_role_control(client, app):
    with database_connection(app) as connection:
        row = connection.execute(
            "SELECT password_hash FROM users WHERE email = 'faculty@bgscet.ac.in'"
        ).fetchone()
    assert row["password_hash"] != "faculty123"
    response = sign_in(client, "faculty@bgscet.ac.in", "faculty123")
    assert b"Your quizzes" in response.data
    assert client.get("/student").status_code == 403
    assert client.post(
        "/login",
        data={"identifier": "faculty@bgscet.ac.in", "password": "wrong"},
    ).status_code == 200


def test_scrum_9_student_can_sign_in_with_usn(client):
    response = sign_in(client, "1BG23CS001", "student123")
    assert b"Assigned quizzes" in response.data
    assert b"5th Sem Software Engineering &amp; Agile Fundamentals" in response.data


def test_scrum_10_password_reset_updates_hashed_password(client, app):
    response = client.post(
        "/reset-password",
        data={"identifier": "1BG23CS001", "new_password": "updated-pass-123"},
        follow_redirects=True,
    )
    assert b"password has been updated" in response.data
    assert b"Assigned quizzes" in sign_in(client, "rishitha@bgscet.ac.in", "updated-pass-123").data


def test_scrum_11_faculty_enrolls_students_and_toggles_quiz_access(client, app):
    sign_in(client, "faculty@bgscet.ac.in", "faculty123")
    added = client.post(
        "/faculty/roster",
        data={
            "student_name": "Test Student",
            "student_email": "test.student@bgscet.ac.in",
            "student_usn": "1BG23CS099",
            "student_password": "teststudent123",
        },
        follow_redirects=True,
    )
    assert b"Student added to the roster" in added.data
    quiz_id = sample_quiz_id(app)
    with database_connection(app) as connection:
        selected_ids = [
            str(row["id"])
            for row in connection.execute(
                "SELECT id FROM users WHERE role = 'student' AND usn != '1BG23CS001'"
            )
        ]
    response = client.post(
        "/faculty/roster",
        data={"quiz_{}".format(quiz_id): selected_ids},
        follow_redirects=True,
    )
    assert b"permissions saved" in response.data
    with database_connection(app) as connection:
        assignment = connection.execute(
            "SELECT 1 FROM quiz_assignments WHERE quiz_id = ? AND student_id = ?",
            (quiz_id, student_id(app)),
        ).fetchone()
    assert assignment is None


def test_scrum_12_faculty_creates_quiz_with_mcqs(client, app):
    sign_in(client, "faculty@bgscet.ac.in", "faculty123")
    response = client.post(
        "/faculty/quizzes/new",
        data={
            "title": "Agile Checkpoint",
            "subject": "Agile",
            "duration_minutes": "15",
            "question_text": ["What is iterative delivery?"],
            "option_a": ["Delivering in increments"],
            "option_b": ["One final release only"],
            "option_c": ["Skipping review"],
            "option_d": ["Avoiding planning"],
            "correct_option": ["A"],
            "explanation": ["Work is delivered in small increments."],
        },
        follow_redirects=True,
    )
    assert b"Agile Checkpoint" in response.data
    with database_connection(app) as connection:
        quiz = connection.execute(
            "SELECT * FROM quizzes WHERE title = 'Agile Checkpoint'"
        ).fetchone()
        question = connection.execute(
            "SELECT * FROM questions WHERE quiz_id = ?", (quiz["id"],)
        ).fetchone()
        assignment_count = connection.execute(
            "SELECT COUNT(*) FROM quiz_assignments WHERE quiz_id = ?", (quiz["id"],)
        ).fetchone()[0]
    assert quiz["duration_minutes"] == 15
    assert question["correct_option"] == "A"
    assert question["explanation"] == "Work is delivered in small increments."
    assert assignment_count == 3


def test_scrum_13_student_dashboard_lists_quiz_details_and_attempt_state(client):
    sign_in(client, "rishitha@bgscet.ac.in", "student123")
    response = client.get("/student")
    assert b"10 questions" in response.data
    assert b"10 min" in response.data
    assert b"Not started" in response.data
    assert b"Start quiz" in response.data


def test_scrum_14_server_timer_submits_when_deadline_expires(client, app):
    sign_in(client, "rishitha@bgscet.ac.in", "student123")
    response = client.get("/student/quizzes/{}/exam".format(sample_quiz_id(app)))
    assert b"Time remaining" in response.data
    attempt = active_attempt(app)
    started_at = (datetime.now(timezone.utc) - timedelta(minutes=11)).isoformat()
    with database_connection(app) as connection:
        connection.execute(
            "UPDATE exam_attempts SET started_at = ? WHERE id = ?",
            (started_at, attempt["id"]),
        )
        connection.commit()
    expired = client.get("/student/quizzes/{}/exam".format(sample_quiz_id(app)))
    assert expired.status_code == 302
    assert "/student/attempts/{}/score".format(attempt["id"]) in expired.headers["Location"]
    with database_connection(app) as connection:
        result = connection.execute(
            "SELECT status, score, submitted_at FROM exam_attempts WHERE id = ?",
            (attempt["id"],),
        ).fetchone()
    assert result["status"] == "submitted"
    assert result["score"] == 0
    assert result["submitted_at"]


def test_scrum_15_student_saves_navigation_answers_and_review_flags(client, app):
    sign_in(client, "rishitha@bgscet.ac.in", "student123")
    exam_page = client.get("/student/quizzes/{}/exam".format(sample_quiz_id(app)))
    assert b"Question 1 of 10" in exam_page.data
    assert b"data-question-index=" in exam_page.data
    assert b"Next" in exam_page.data
    assert b"Mark for review" in exam_page.data
    attempt = active_attempt(app)
    with database_connection(app) as connection:
        question = connection.execute(
            "SELECT id FROM questions WHERE quiz_id = ? ORDER BY id LIMIT 1",
            (attempt["quiz_id"],),
        ).fetchone()
    response = client.post(
        "/student/attempts/{}/save".format(attempt["id"]),
        json={"answers": {str(question["id"]): "A"}, "flagged": [str(question["id"])]},
    )
    assert response.json == {"status": "saved"}
    with database_connection(app) as connection:
        saved = json.loads(
            connection.execute(
                "SELECT answers_json FROM exam_attempts WHERE id = ?", (attempt["id"],)
            ).fetchone()["answers_json"]
        )
    assert saved["answers"][str(question["id"])] == "A"
    assert saved["flagged"] == [str(question["id"])]


def test_invalid_answer_payload_values_are_ignored_without_server_error(client, app):
    sign_in(client, "rishitha@bgscet.ac.in", "student123")
    client.get("/student/quizzes/{}/exam".format(sample_quiz_id(app)))
    attempt = active_attempt(app)
    response = client.post(
        "/student/attempts/{}/save".format(attempt["id"]),
        json={"answers": {"1": ["not", "an", "option"]}, "flagged": []},
    )
    assert response.status_code == 200
    with database_connection(app) as connection:
        saved = json.loads(
            connection.execute(
                "SELECT answers_json FROM exam_attempts WHERE id = ?", (attempt["id"],)
            ).fetchone()["answers_json"]
        )
    assert saved["answers"] == {}


def test_scrum_16_submission_grades_answers_and_unanswered_as_zero(client, app):
    sign_in(client, "rishitha@bgscet.ac.in", "student123")
    client.get("/student/quizzes/{}/exam".format(sample_quiz_id(app)))
    attempt = active_attempt(app)
    with database_connection(app) as connection:
        question_id = connection.execute(
            "SELECT id FROM questions WHERE quiz_id = ? ORDER BY id LIMIT 1",
            (attempt["quiz_id"],),
        ).fetchone()["id"]
    response = client.post(
        "/student/attempts/{}/submit".format(attempt["id"]),
        json={"answers": {str(question_id): "A"}, "flagged": []},
    )
    assert response.json["status"] == "submitted"
    with database_connection(app) as connection:
        result = connection.execute(
            "SELECT status, score FROM exam_attempts WHERE id = ?", (attempt["id"],)
        ).fetchone()
    assert result["status"] == "submitted"
    assert result["score"] == 1


def test_scrum_17_student_sees_scorecard_and_explanations(client, app):
    sign_in(client, "rishitha@bgscet.ac.in", "student123")
    quiz_id = sample_quiz_id(app)
    client.get("/student/quizzes/{}/exam".format(quiz_id))
    attempt = active_attempt(app)
    client.post(
        "/student/attempts/{}/submit".format(attempt["id"]),
        json={"answers": {}, "flagged": []},
    )
    response = client.get("/student/attempts/{}/score".format(attempt["id"]))
    assert b"Your scorecard" in response.data
    assert b">0<small> / 10</small>" in response.data
    assert b"Scrum teams work in time-boxed iterations known as sprints." in response.data
    assert b"Unanswered" in response.data


def test_scrum_18_faculty_report_shows_class_and_question_analytics(client, app):
    sign_in(client, "rishitha@bgscet.ac.in", "student123")
    quiz_id = sample_quiz_id(app)
    client.get("/student/quizzes/{}/exam".format(quiz_id))
    attempt = active_attempt(app)
    client.post(
        "/student/attempts/{}/submit".format(attempt["id"]),
        json={"answers": {}, "flagged": []},
    )
    client.post("/logout")
    sign_in(client, "faculty@bgscet.ac.in", "faculty123")
    response = client.get("/faculty/quizzes/{}/report".format(quiz_id))
    assert b"Class average" in response.data
    assert b"Highest score" in response.data
    assert b"Lowest score" in response.data
    assert b"Question-wise accuracy" in response.data
    assert b"Rishitha R" in response.data


def test_scrum_19_faculty_exports_required_csv_columns(client, app):
    sign_in(client, "rishitha@bgscet.ac.in", "student123")
    quiz_id = sample_quiz_id(app)
    client.get("/student/quizzes/{}/exam".format(quiz_id))
    attempt = active_attempt(app)
    client.post(
        "/student/attempts/{}/submit".format(attempt["id"]),
        json={"answers": {}, "flagged": []},
    )
    client.post("/logout")
    sign_in(client, "faculty@bgscet.ac.in", "faculty123")
    response = client.get("/faculty/quizzes/{}/export.csv".format(quiz_id))
    rows = list(csv.reader(io.StringIO(response.get_data(as_text=True))))
    assert rows[0] == [
        "Student USN",
        "Student Name",
        "Email",
        "Quiz Title",
        "Score",
        "Total Questions",
        "Percentage",
        "Submitted Timestamp",
    ]
    assert rows[1][0:3] == ["1BG23CS001", "Rishitha R", "rishitha@bgscet.ac.in"]
    assert response.mimetype == "text/csv"


def test_scrum_32_refresh_keeps_server_start_time_remaining_time_and_saved_answers(
    client, app
):
    sign_in(client, "rishitha@bgscet.ac.in", "student123")
    quiz_id = sample_quiz_id(app)
    client.get("/student/quizzes/{}/exam".format(quiz_id))
    attempt = active_attempt(app)
    started_at = (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat()
    with database_connection(app) as connection:
        question_id = connection.execute(
            "SELECT id FROM questions WHERE quiz_id = ? ORDER BY id LIMIT 1",
            (quiz_id,),
        ).fetchone()["id"]
        connection.execute(
            """UPDATE exam_attempts SET started_at = ?, answers_json = ?
               WHERE id = ?""",
            (
                started_at,
                json.dumps(
                    {"answers": {str(question_id): "B"}, "flagged": [str(question_id)]}
                ),
                attempt["id"],
            ),
        )
        connection.commit()
    first = client.get("/student/quizzes/{}/exam".format(quiz_id))
    second = client.get("/student/quizzes/{}/exam".format(quiz_id))
    first_remaining = int(re.search(rb'data-remaining="(\d+)"', first.data).group(1))
    second_remaining = int(re.search(rb'data-remaining="(\d+)"', second.data).group(1))
    assert first_remaining <= 480
    assert first_remaining > 470
    assert second_remaining <= first_remaining
    with database_connection(app) as connection:
        persisted = connection.execute(
            "SELECT started_at, answers_json FROM exam_attempts WHERE id = ?",
            (attempt["id"],),
        ).fetchone()
    assert persisted["started_at"] == started_at
    restored = json.loads(persisted["answers_json"])
    assert restored["answers"][str(question_id)] == "B"
    assert restored["flagged"] == [str(question_id)]


def test_faculty_dashboard_kpis_actions_and_quiz_status_toggle(client, app):
    sign_in(client, "faculty@bgscet.ac.in", "faculty123")
    response = client.get("/faculty")
    assert response.status_code == 200
    assert b"Welcome, Prof. Pratyaksha S." in response.data
    assert b"Total Quizzes Created" in response.data
    assert b"Active Quizzes" in response.data
    assert b"Total Student Submissions" in response.data
    assert b"Class Average Score" in response.data
    assert b"Analytics Report" in response.data
    quiz_id = sample_quiz_id(app)
    toggled = client.post("/faculty/quizzes/{}/toggle-active".format(quiz_id))
    assert toggled.status_code == 302
    with database_connection(app) as connection:
        is_active = connection.execute(
            "SELECT is_active FROM quizzes WHERE id = ?", (quiz_id,)
        ).fetchone()["is_active"]
    assert is_active == 0
    closed_dashboard = client.get("/faculty")
    assert b"Closed" in closed_dashboard.data


def test_faculty_can_add_mcqs_to_existing_quiz(client, app):
    sign_in(client, "faculty@bgscet.ac.in", "faculty123")
    quiz_id = sample_quiz_id(app)
    form = client.get("/faculty/quizzes/{}/questions/new".format(quiz_id))
    assert form.status_code == 200
    assert b"Add MCQs to 5th Sem Software Engineering" in form.data
    response = client.post(
        "/faculty/quizzes/{}/questions/new".format(quiz_id),
        data={
            "question_text": ["What is a sprint?"],
            "option_a": ["A time-boxed iteration"],
            "option_b": ["A project closure report"],
            "option_c": ["A database table"],
            "option_d": ["A programming language"],
            "correct_option": ["A"],
            "explanation": ["A sprint is a fixed-length iteration."],
        },
        follow_redirects=True,
    )
    assert b"Questions added to the quiz" in response.data
    with database_connection(app) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM questions WHERE quiz_id = ?", (quiz_id,)
        ).fetchone()[0]
    assert count == 11


def test_student_dashboard_shows_profile_resume_state_and_exam_history(client, app):
    sign_in(client, "rishitha@bgscet.ac.in", "student123")
    quiz_id = sample_quiz_id(app)
    initial = client.get("/student")
    assert b"Rishitha R" in initial.data
    assert b"1BG23CS001" in initial.data
    assert b"rishitha@bgscet.ac.in" in initial.data
    assert b"Average Score" in initial.data
    client.get("/student/quizzes/{}/exam".format(quiz_id))
    attempt = active_attempt(app)
    resumed = client.get("/student")
    assert b"In Progress" in resumed.data
    assert b"Resume Exam" in resumed.data
    assert b"Time Remaining" in resumed.data
    client.post(
        "/student/attempts/{}/submit".format(attempt["id"]),
        json={"answers": {}, "flagged": []},
    )
    history = client.get("/student")
    assert b"Completed Exam History" in history.data
    assert b"View Scorecard" in history.data
    assert b"Completed Quizzes" in history.data

