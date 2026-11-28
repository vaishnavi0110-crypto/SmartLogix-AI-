# SMARTLOGIX AI

### Global Shipping Intelligence Platform

SMARTLOGIX AI is a shipping and logistics management platform designed to simplify shipment operations, freight rate management, customer management, tracking, finance operations, and business analytics.

The platform combines role-based authentication, shipment management, operational insights, and an AI-powered logistics assistant in one application.

## Key Features

- Interactive dashboard with shipment statistics
- Shipment creation and management
- Shipment tracking and status updates
- New shipping bookings
- Simulated freight rate search
- Customer management
- Business analytics and reports
- Finance management
- E-Way Bill management
- Proof of Delivery (POD)
- Rule-based AI logistics assistant
- Role-based authentication and access control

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

SMARTLOGIX AI supports role-based access control.

- **Admin:** Manages the application, users, and overall system operations.
- **Accounts:** Handles finance-related activities and account information.
- **CRM:** Manages customer-related information and customer support activities.
- **Operations:** Handles shipment operations, tracking, and delivery activities.

Access to application pages and information depends on the assigned role and permissions.

## Prerequisites

Install the following before running the project:

- Python 3.10 or later
- Node.js and npm
- Git
- Visual Studio Code (recommended)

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

Open `.env` and configure the required environment variables.

Generate a secure JWT secret using:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Copy the generated value into `JWT_SECRET_KEY` in `.env`.

**Security:** Never share or upload your `.env` file, passwords, API keys, or access tokens.

### 3. Set Up the Backend

Create a Python virtual environment from the project root:

```powershell
python -m venv .venv
```

Activate the virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks script execution, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
```

Then activate the environment again:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install backend dependencies:

```powershell
python -m pip install -r backend/requirements.txt
```

### 4. Create the Admin Account

After configuring the environment and installing dependencies, run:

```powershell
python -m backend.create_admin
```

Follow the prompts to create the initial administrator account.

Keep the administrator credentials secure.

### 5. Start the Backend Server

From the project root, run:

```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8002 --reload
```

Backend API:

`http://127.0.0.1:8002`

Interactive API documentation:

`http://127.0.0.1:8002/docs`

### 6. Set Up the Frontend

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

Open the local URL shown in the terminal.

Default Vite address:

`http://localhost:5173`

## Database

- **Database:** SQLite
- **Database file:** `smartlogix.db`
- **Database configuration:** `backend/app/database.py`

The database stores application information such as users, shipment records, and other operational data.

## Project Structure

```text
SmartLogix-AI-/
|
|-- backend/
|   |-- app/
|   |   |-- models/
|   |   |-- routers/
|   |   |-- services/
|   |   |-- database.py
|   |-- main.py
|   |-- requirements.txt
|
|-- frontend/
|   |-- public/
|   |-- src/
|   |   |-- assets/
|   |   |-- pages/
|   |   |-- sections/
|   |-- package.json
|   |-- vite.config.js
|
|-- tests/
|   |-- crm_ai_test.py
|   |-- operations_ai_test.py
|
|-- .env.example
|-- .gitignore
|-- README.md
```

## Testing

SMARTLOGIX AI includes test scripts for validating AI assistant responses.

### CRM AI Testing

Run from the project root:

```powershell
python tests/crm_ai_test.py
```

### Operations AI Testing

Run from the project root:

```powershell
python tests/operations_ai_test.py
```

The test scripts connect to the backend and check the AI assistant's responses to predefined questions.

Use valid test account credentials when prompted.

### Backend Syntax Validation

Check the backend Python files:

```powershell
python -m compileall -q backend
```

### Frontend Production Build

Navigate to the frontend directory:

```powershell
cd frontend
```

Run:

```powershell
npm run build
```

A successful build indicates that the frontend production compilation completed without build errors.

## Security Notes

- Keep `.env` private.
- Use a strong JWT secret.
- Never commit passwords, API keys, or access tokens.
- Use secure password hashing.
- Protect user information through role-based access control.
- Use HTTPS and production-grade configuration before deployment.
- Review environment variables and security settings before hosting the application publicly.

## Project Purpose

SMARTLOGIX AI demonstrates a logistics management platform that combines shipment operations, tracking, freight rate management, customer management, finance-related activities, analytics, and role-based access in one application.

The main objective is to improve logistics workflow visibility, simplify shipment management, and support operational decision-making through an integrated digital platform.

---

**SMARTLOGIX AI – Global Shipping Intelligence Platform**