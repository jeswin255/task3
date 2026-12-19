# FORMA

FORMA is a small-team project workspace built with Django, SQLite, server-rendered templates, custom CSS, and vanilla JavaScript.

## Requirements

- Python 3.10 or newer
- pip

## Setup

From the project directory, create and activate a virtual environment, then install the dependencies:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Apply database migrations:

```powershell
python manage.py migrate
```

Optional: load an idempotent demonstration workspace with sample projects, tasks, comments, and notifications:

```powershell
python manage.py seed_demo
```

Demo sign-in: `alex`, `sam`, or `jules` with password `forma-demo`.

Run the local development server:

```powershell
python manage.py runserver
```

Visit <http://127.0.0.1:8000/>. Create an account to start from a clean workspace or use a demo account.

## Useful commands

```powershell
python manage.py check
python manage.py test
python manage.py makemigrations
```

The local SQLite database is `db.sqlite3` and is ignored by Git. Local settings use a development-only key while `FORMA_DEBUG` is enabled. The app reads `FORMA_SECRET_KEY`, `FORMA_DEBUG`, and `FORMA_ALLOWED_HOSTS` from the process environment; `.env.example` documents their names but is not automatically loaded. For a production-like run in PowerShell, set them before starting Django:

```powershell
$env:FORMA_SECRET_KEY = "<a-long-random-secret>"
$env:FORMA_DEBUG = "0"
$env:FORMA_ALLOWED_HOSTS = "your-hostname.example"
python manage.py check --deploy
python manage.py runserver
```

The app refuses to start with debug disabled and no `FORMA_SECRET_KEY`. Demo accounts are only assigned the documented demo password when the command creates them; an existing account with one of those usernames keeps its current password.
