# GridFlow WMS — API (Django REST Framework)

Backend REST API for the 5×5 Automated Shuttle Warehouse Management System.

## Supported Python Version

- **Python 3.11+** (tested on Python 3.13.7)

## Setup & Local Execution

1. Create and activate a virtual environment:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run database migrations:
   ```bash
   python manage.py migrate --noinput
   ```
4. Seed demo accounts, 5×5 grid locations, shuttle, sample pallets, and 6-day occupancy history:
   ```bash
   export EVAL_ADMIN_USERNAME=demo_admin
   export EVAL_ADMIN_PASSWORD='<disposable-admin-password>'
   export EVAL_AUDITOR_USERNAME=demo_auditor
   export EVAL_AUDITOR_PASSWORD='<disposable-auditor-password>'
   export EVAL_TECHNICIAN_USERNAME=demo_technician
   export EVAL_TECHNICIAN_PASSWORD='<disposable-technician-password>'
   python manage.py seed_demo
   ```
5. Start the development server:
   ```bash
   python manage.py runserver 127.0.0.1:8000 --noreload
   ```

## Environment Variables

See `.env.example` for all supported environment variables:

- `SQLITE_PATH`: Path to the SQLite database file for local evaluation (defaults to `./db.sqlite3`).
- `DATABASE_URL`: Optional PostgreSQL connection string for hosted deployment (takes precedence over `SQLITE_PATH`).
- `DJANGO_SECRET_KEY`: Django secret key (required in production).
- `DJANGO_DEBUG`: `True` or `False`.
- `DJANGO_ALLOWED_HOSTS`: Comma-separated allowed hosts (e.g., `127.0.0.1,localhost`).
- `CORS_ALLOWED_ORIGINS`: Comma-separated allowed frontend origins.
- `EVAL_ADMIN_USERNAME`, `EVAL_ADMIN_PASSWORD`, `EVAL_AUDITOR_USERNAME`, `EVAL_AUDITOR_PASSWORD`, `EVAL_TECHNICIAN_USERNAME`, `EVAL_TECHNICIAN_PASSWORD`: Required by `seed_demo` to create/update the three demo accounts idempotently.

## Local vs. Hosted Operation

- **Local evaluation** uses SQLite (`SQLITE_PATH`) and `manage.py runserver --noreload`.
- **Hosted deployment** uses a managed PostgreSQL database via `DATABASE_URL`, `gunicorn config.wsgi:application`, `DJANGO_DEBUG=False`, and WhiteNoise for static assets.

## Running API Tests

```bash
python manage.py test
```

