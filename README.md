# GeneConnect India

A platform connecting five stakeholders in India's genetic healthcare ecosystem — patients, researchers, government, NGOs, and doctors — through a shared, live database.

## Tech Stack

- Python 3.11+ / Flask 3
- SQLite (local) / PostgreSQL (Render)
- Flask-SQLAlchemy, Flask-Login
- Jinja2 templates + vanilla JS
- Chart.js (CDN) for government dashboard
- Dark theme: `#0a0a0a` background, `#4ade80` acid-green accents

## Local Setup

```bash
# 1. Clone / navigate into the project
cd geneconnect-india

# 2. Create and activate a virtual environment
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the app
python app.py
```

Visit http://localhost:5000

The database is created and seeded automatically on first run.

## Demo Logins (password: `demo1234`)

| Role           | Email                   |
|----------------|-------------------------|
| Patient        | patient@demo.com        |
| Researcher     | researcher@demo.com     |
| Government     | government@demo.com     |
| NGO            | ngo@demo.com            |
| Doctor         | doctor@demo.com         |

Demo shortcuts are available directly on the sign-in page — just click the role button.

## Deploy to Render

### Option A — SQLite (ephemeral, data resets on each deploy)

1. Push this repository to GitHub.
2. Create a new **Web Service** on [render.com](https://render.com).
3. Connect your GitHub repo.
4. Set:
   - **Build command:** `pip install -r requirements.txt`
   - **Start command:** `gunicorn app:app`
   - **Environment:** Python 3
5. Deploy. The app self-initialises and seeds on first boot.

### Option B — PostgreSQL (persistent, recommended)

1. Follow steps 1–4 above.
2. In your Render dashboard, create a **PostgreSQL** database instance.
3. Copy the **Internal Database URL** from the PostgreSQL instance.
4. Add an environment variable to your Web Service:
   - Key: `DATABASE_URL`
   - Value: `<your Render PostgreSQL internal URL>`
5. Add a second env var:
   - Key: `SECRET_KEY`
   - Value: any long random string (e.g. `openssl rand -hex 32`)
6. Deploy.

`app.py` automatically rewrites `postgres://` → `postgresql://` for SQLAlchemy compatibility.

## Cross-Portal Data Loop

```
Patient logs symptom (share_anonymously=ON)
       │
       ▼
 SymptomReport table (share_anonymously=True)
       │
       ├──► Researcher cases table  (SELECT * WHERE share_anonymously=True)
       │
       └──► Government condition chart  (GROUP BY suspected_condition WHERE share_anonymously=True)

NGO funds a Research project
       │
       ▼
 Funding row inserted + Research.funding_raised += amount
       │
       ├──► NGO impact tracker  (recalculated on every dashboard load)
       │
       └──► Researcher & NGO project pages  (live funding_raised / funding_goal %)
```

Nothing is hardcoded — every dashboard aggregates fresh from the database on each request.

## Project Structure

```
geneconnect-india/
├── app.py               # All models, routes, seed data
├── requirements.txt
├── Procfile
├── README.md
└── templates/
    ├── base.html
    ├── index.html
    ├── auth/            login.html, register.html
    ├── patient/         dashboard, symptoms, forum, resources
    ├── researcher/      dashboard, cases, projects
    ├── government/      dashboard (Chart.js)
    ├── ngo/             dashboard, projects
    └── doctor/          dashboard, flag, directory
```
