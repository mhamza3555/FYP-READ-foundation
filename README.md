# FYP READ Foundation

This final-year project brings trainer profiles, feedback, attendance and learning gain analysis into a single dashboard. The application uses React and Vite for the frontend, FastAPI for the backend and PostgreSQL for storage.

## Local development

Install Python, Node.js and PostgreSQL. From the project root in PowerShell, create a Python environment and install the backend dependencies.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Set `DATABASE_URL` in your local `backend/.env` to a PostgreSQL connection string for your own development database. Initialize the schema, create your first administrator and start the API.

```powershell
python init_db.py
python create_auth_user.py --username local_admin --role admin
python -m uvicorn main:app --reload
```

In a second terminal, start the frontend from the project root.

```powershell
cd frontend
npm ci
npm run dev
```

Open [the local dashboard](http://localhost:5173) and sign in. Use Dataset Management to validate and import approved workbooks. Use synthetic records for development.

## Data and documentation

The public repository contains application code and documentation. Credentials, training records, workbooks and database copies stay local. Data-dependent views require imported records. The supplementary school, employee and HR examples also expect separate CSV files under `backend/data/` as specified in their loaders.

- [Dataset management, validation and access control](backend/MODULE_1.md)
- [Learning gain reports and comparison rules](backend/MODULE_4.md)
