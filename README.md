# Orion — Online Quiz / Exam Portal

**Jira project space:** Orion · **Project key:** `SCRUM`  
**Project:** 5th-semester Computer Science Engineering Agile mini-project  
**Institution:** BGS College of Engineering and Technology (BGSCET)  
**Project guide:** Mrs. Pratyaksha S

Orion is a local, self-contained quiz portal built with Flask, SQLite, Jinja templates, CSS, and vanilla JavaScript. Faculty can build and assign MCQ quizzes, manage roster access, review class analytics, and export results. Students can take a timed exam, save answers and review flags, and receive an automatically graded scorecard with explanations.

## Team and Scrum responsibilities

| Member | Scrum role | Project contributions |
|---|---|---|
| Rishitha R | Product Owner | Authored Epics `SCRUM-5`, `SCRUM-6`, `SCRUM-7`, all 12 user stories, acceptance criteria, and backlog priorities |
| Harini S | Scrum Master & Tester | Managed Sprints 1 and 2, test cases, QA verification, and logged/verified Bug `SCRUM-32` |
| Revaa M | Developer | Implemented modules and database schemas, sub-tasks `SCRUM-26`–`SCRUM-31`, and the server-side timer fix for `SCRUM-32` |

Structured project information is also available in [`project_metadata.json`](project_metadata.json).

## Run locally

Requires Python 3.9 or newer.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). The `quiz_portal.db` SQLite database is created and seeded automatically on first startup. No external service or frontend build is needed.

Set `QUIZ_SECRET_KEY` to a private random value when using the app beyond a local demonstration. Set `QUIZ_DB_PATH` if the database should be stored at a different location. For example:

```powershell
$env:QUIZ_SECRET_KEY = "replace-with-a-private-random-value"
$env:QUIZ_DB_PATH = "C:\path\to\quiz_portal.db"
python app.py
```

## Demo accounts

| Role | Email / USN | Password | Name |
|---|---|---|---|
| Faculty | `faculty@bgscet.ac.in` | `faculty123` | Prof. Pratyaksha S |
| Student | `rishitha@bgscet.ac.in` or `1BG23CS001` | `student123` | Rishitha R |
| Student | `harini@bgscet.ac.in` or `1BG23CS002` | `student123` | Harini S |
| Student | `revaa@bgscet.ac.in` or `1BG23CS003` | `student123` | Revaa M |

The seeded quiz is **5th Sem Software Engineering & Agile Fundamentals**, with 10 MCQs, a 10-minute duration, and all three demo students assigned.

## Run tests

```powershell
pytest
```

The suite creates an isolated temporary SQLite database per test. It covers each user story `SCRUM-8`–`SCRUM-19` and explicitly checks the `SCRUM-32` refresh/deadline regression.

## Routes and Jira traceability

| Route / file | Access | Jira coverage |
|---|---|---|
| `/login`, `/logout` | Public / signed-in | `SCRUM-8`, `SCRUM-9` |
| `/reset-password` | Public | `SCRUM-10` |
| `/faculty` | Faculty | `SCRUM-5`, `SCRUM-8`, `SCRUM-11` |
| `/faculty/quizzes/new` | Faculty | `SCRUM-12`, `SCRUM-26`, `SCRUM-28`, `SCRUM-29` |
| `/faculty/roster` | Faculty | `SCRUM-11` |
| `/faculty/quizzes/<id>/report` | Faculty | `SCRUM-18` |
| `/faculty/quizzes/<id>/export.csv` | Faculty | `SCRUM-19` |
| `/student` | Student | `SCRUM-9`, `SCRUM-13` |
| `/student/quizzes/<id>/exam` | Assigned student | `SCRUM-14`, `SCRUM-15`, `SCRUM-32` |
| `/student/attempts/<id>/save` | Attempt owner | `SCRUM-15`, `SCRUM-32` |
| `/student/attempts/<id>/submit` | Attempt owner | `SCRUM-14`, `SCRUM-16` |
| `/student/attempts/<id>/score` | Attempt owner | `SCRUM-17` |
| `app.py` | Backend | `SCRUM-8`–`SCRUM-19`, `SCRUM-27`, `SCRUM-28`, `SCRUM-30`, `SCRUM-31`, `SCRUM-32` |
| `templates/` | Jinja UI | `SCRUM-8`–`SCRUM-19`, `SCRUM-26`, `SCRUM-29` |
| `static/app.js`, `static/style.css` | Browser UI | `SCRUM-13`–`SCRUM-17`, `SCRUM-26`, `SCRUM-29`, `SCRUM-32` |
| `tests/test_portal.py` | Automated QA | `SCRUM-8`–`SCRUM-19`, `SCRUM-32` |
| `project_metadata.json`, `README.md` | Project context | `SCRUM-5`–`SCRUM-7`, `SCRUM-8`–`SCRUM-19`, `SCRUM-26`–`SCRUM-32` |

### Jira epics, stories, and implementation details

- **`SCRUM-5` — User Authentication and Profiles:** hashed-password login, faculty/student role checks, password reset, roster enrollment, and per-quiz student permissions.
- **`SCRUM-6` — Quiz Creation and Exam Engine:** quiz authoring, four-option MCQs and explanations, student quiz dashboard, server-timed attempts, question navigation, review flags, and automatic grading.
- **`SCRUM-7` — Evaluation and Performance Reports:** scorecards with explanations, class and question analytics, and CSV export.
- **`SCRUM-8`–`SCRUM-11`:** faculty/student authentication, password reset, and roster/access management.
- **`SCRUM-12`–`SCRUM-16`:** quiz creation and sample data, assigned quiz listing, timed exam, navigation/review flags, and automatic MCQ evaluation.
- **`SCRUM-17`–`SCRUM-19`:** instant scorecards, faculty analytics, and downloadable CSV results.
- **`SCRUM-26`:** quiz details form UI in `templates/create_quiz.html`.
- **`SCRUM-27`:** `quizzes` schema in `app.py`.
- **`SCRUM-28`:** validated quiz creation route in `app.py`.
- **`SCRUM-29`:** repeatable four-option MCQ form and explanation field.
- **`SCRUM-30`:** `questions` schema linked to quizzes in `app.py`.
- **`SCRUM-31` and `SCRUM-4`:** idempotent demo seed with the complete 10-question quiz, accounts, and assignments.
- **`SCRUM-32` — Timer resets on refresh:** `exam_attempts` stores the server-side start time, answer JSON, flags, submission state, and score. Every exam load calculates remaining time from the original start; saved answers and flags are restored. An expired attempt is submitted and graded on the server. The regression test refreshes the active exam and verifies the start time and elapsed countdown are preserved.

The provided requirements do not describe separate work items for `SCRUM-20`–`SCRUM-25`; no extra story scope has been inferred for those keys.

## Database

SQLite creates the following tables at startup:

- `users`: faculty/student accounts with Werkzeug password hashes.
- `quizzes`: quiz title, subject, duration, creator, active state, and creation time.
- `questions`: quiz-linked MCQs, answer key, and explanation.
- `quiz_assignments`: student access permissions per quiz.
- `exam_attempts`: start/submission timestamps, status, score, and saved answers/review flags.

The sample seed is applied only when the user table is empty. Student answer submissions are validated against question IDs belonging to that attempt's quiz. Correct answers are not included in the live exam page.

## Jira-keyed Git commit sequence

The workspace starts without a Git repository. To make the local history reflect individual Jira work items, initialize Git and stage only each story's corresponding changes before its commit. Use the commit subjects below as the work is staged incrementally:

```text
git init
git commit -m "SCRUM-5: establish authentication and user profiles"
git commit -m "SCRUM-6: build quiz and exam engine"
git commit -m "SCRUM-7: add evaluation and performance reports"
git commit -m "SCRUM-8: implement faculty secure login"
git commit -m "SCRUM-9: enable student email and USN login"
git commit -m "SCRUM-10: add password recovery"
git commit -m "SCRUM-11: manage student roster and quiz access"
git commit -m "SCRUM-12: create quizzes and multiple-choice questions"
git commit -m "SCRUM-13: show assigned quizzes on student dashboard"
git commit -m "SCRUM-14: persist exam timer and submit on expiry"
git commit -m "SCRUM-15: add exam navigation and review flags"
git commit -m "SCRUM-16: automatically grade quiz submissions"
git commit -m "SCRUM-17: show scorecard and answer explanations"
git commit -m "SCRUM-18: report class and question performance"
git commit -m "SCRUM-19: export quiz results to CSV"
git commit -m "SCRUM-26: design quiz details form"
git commit -m "SCRUM-27: create quizzes database table"
git commit -m "SCRUM-28: validate and save quiz details"
git commit -m "SCRUM-29: build add MCQ form"
git commit -m "SCRUM-30: create quiz questions database table"
git commit -m "SCRUM-31: seed complete sample quiz"
git commit -m "SCRUM-32: fix timer reset on exam refresh"
```

The commit list is a suggested Jira-linked history; commits should be made after their matching changes are staged, rather than replayed against the final tree as empty commits.
