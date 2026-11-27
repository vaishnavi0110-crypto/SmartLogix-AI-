# SMARTLOGIX

### Global Shipping Intelligence Platform

SMARTLOGIX is a shipping and logistics management platform for managing shipment bookings, freight rates, customers, tracking, finance operations, and business analytics.

## Key Features

- Dashboard and shipment statistics
- Shipment creation and management
- Shipment tracking
- New shipping bookings
- Simulated freight rate search
- Customer management
- Business analytics
- Finance management
- E-Way Bill management
- Proof of Delivery (POD)
- Rule-based logistics assistant
- Role-based authentication

## Technology Stack

### Frontend
- React 19
- Vite
- JavaScript
- Axios
- Recharts
- Lucide React
- React Leaflet and Leaflet
- jsPDF
- React Hot Toast
- Framer Motion
- React Router DOM

### Backend
- Python
- FastAPI
- SQLAlchemy
- Pydantic
- SQLite

### Data Processing and Security
- Pandas
- NumPy
- Scikit-learn
- Joblib
- JWT Authentication
- Argon2 Password Hashing
- python-dotenv

## User Roles

- Admin
- Accounts
- CRM
- Operations

Access to application pages depends on the assigned role and permissions.

## Prerequisites

Install the following before running the project:

- Python 3.10 or later
- Node.js and npm
- Git

## Installation and Setup

### 1. Clone the Repository

```bash
git clone https://github.com/vaishnavi0110-crypto/SmartLogix-AI-.git
cd SmartLogix-AI-
```

### 2. Configure Environment Variables

Create a `.env` file in the project root using `.env.example`.

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Open `.env` and replace the placeholder with a strong secret containing at least 32 characters.

You can generate a random secret using:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Copy the generated value into `JWT_SECRET_KEY` in `.env`.

Do not share or upload your `.env` file.

### 3. Set Up the Backend

Create and activate a Python virtual environment from the project root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install backend dependencies:

```powershell
python -m pip install -r backend/requirements.txt
```

Start the backend server:

```powershell
python -m uvicorn backend.main:app --reload --port 8002
```

Backend API:

`http://127.0.0.1:8002`

Interactive API documentation:

`http://127.0.0.1:8002/docs`

### 4. Set Up the Frontend

Open a second terminal and navigate to the frontend directory:

```powershell
cd frontend
```

Install frontend dependencies:

```powershell
npm install
```

Start the frontend development server:

```powershell
npm run dev
```

Open the local URL shown in the terminal. The default Vite address is:

`http://localhost:5173`

## Database

- Database: SQLite
- Database file: `smartlogix.db`
- Database configuration: `backend/app/database.py`

## Project Structure

```text
Smart_Shipping_Rate_Management/
|-- backend/
|   |-- app/
|   |   |-- models/
|   |   |-- routers/
|   |   |-- services/
|   |-- main.py
|   |-- requirements.txt
|-- frontend/
|   |-- public/
|   |-- src/
|   |   |-- assets/
|   |   |-- pages/
|   |   |-- sections/
|   |-- package.json
|   |-- vite.config.js
|-- .env.example
|-- .gitignore
|-- README.md
```

## Build and Validation

Build the frontend for production:

```powershell
cd frontend
npm run build
```

Check the backend Python files:

```powershell
python -m compileall -q backend
```

## Security Notes

- Keep `.env` private.
- Use a strong JWT secret.
- Never commit passwords, API keys, or access tokens.
- Use HTTPS and production-grade configuration before deployment.

## Project Purpose

SMARTLOGIX demonstrates a logistics management platform combining shipment operations, tracking, rate management, analytics, and role-based access in one application.

