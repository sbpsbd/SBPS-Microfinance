# Backend

Django REST Framework API foundation with PostgreSQL configuration.

After starting the database and installing requirements, run:

```powershell
python manage.py makemigrations core
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Health check: `GET http://localhost:8000/api/health/`

The current API is only a foundation. Branch-scoped permissions, authentication policy, financial transaction services, and production audit controls must be implemented and tested before real operations.