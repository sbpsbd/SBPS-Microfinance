# Backend

Django REST Framework API with PostgreSQL configuration. Phase 2 begins with branch, samity, and member records.

After starting the database and installing requirements, run:

```powershell
python manage.py makemigrations core
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Health check: `GET http://localhost:8000/api/health/`

Authenticated API routes:
- `GET /api/branches/`
- `GET, POST /api/samities/`
- `GET, POST, PUT, PATCH, DELETE /api/members/`

Member search uses `?search=...`; filters include `branch`, `samity`, `status`, and `gender`.

The API currently uses Django's basic authenticated-user permission. It does not yet enforce branch-scoped roles or maker-checker controls. Configure authentication and permissions before exposing it beyond a trusted development environment. Use synthetic test data only.