# Windows development setup

Prerequisites: Git for Windows, Docker Desktop with WSL2 backend, and a current browser.

1. Clone the repository: `git clone https://github.com/sbpsbd/SBPS-Microfinance.git`
2. Enter the folder: `cd SBPS-Microfinance`
3. Copy `.env.example` to `.env` and replace every development secret before sharing or deploying.
4. Start the services: `docker compose up --build`
5. Follow the backend README for migrations and creating the first administrator.

This is a development scaffold, not a production deployment. Do not expose the database or Django development server to the public internet. Use synthetic test data only.