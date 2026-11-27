# SMARTLOGIX

### Global Shipping Intelligence Platform

SMARTLOGIX is a shipping and logistics management platform designed to manage shipment bookings, freight rates, customer information, tracking, finance operations, and business analytics.

## Key Features

- **Dashboard:** View shipment statistics and business performance.
- **Shipment Management:** Create and manage shipment records.
- **Shipment Tracking:** Track shipment status and delivery information.
- **New Booking:** Create shipping bookings.
- **Rate Search:** Search and compare simulated shipping rates.
- **Customer Management:** Manage customer information and booking history.
- **Analytics:** Monitor logistics and business performance.
- **Finance Management:** Manage invoices and financial records.
- **E-Way Bill Management:** Manage E-Way Bill information.
- **Proof of Delivery:** Maintain delivery proof records.
- **AI Assistant:** Ask questions about logistics and shipment information using the application's rule-based assistant.
- **Authentication:** Login with role-based access control.

## Technology Stack

### Frontend
- React
- Vite
- JavaScript
- Axios
- Recharts
- Lucide React
- React Leaflet
- Leaflet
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

The application currently supports four staff roles:

- **Admin:** Platform administration and overall management.
- **Accounts:** Invoice, finance, E-Way Bill, and related records.
- **CRM:** Customer and booking management.
- **Operations:** Shipment and booking operations.

Access to application pages depends on the assigned role and permissions.

## Project Structure

```text
Smart_Shipping_Rate_Management/
|
|-- backend/
|   |-- app/
|   |   |-- models/
|   |   |-- routers/
|   |   |-- services/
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
|-- .env.example
|-- .gitignore
|-- README.md
```

## Installation and Setup

### 1. Clone the Repository

```bash
git clone https://github.com/vaishnavi0110-crypto/SmartLogix-AI-.git
cd SmartLogix-AI-
```

### 2. Backend Setup

Create a virtual environment:

```powershell
python -m venv .venv
```

Activate it in Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install backend dependencies:

```powershell
python -m pip install -r backend/requirements.txt
```

Create your environment file:

```powershell
Copy-Item .env.example .env
```

Open `.env` and replace the sample `JWT_SECRET_KEY` with a strong random secret of at least 32 characters. Never upload your actual `.env` file to GitHub.

Start the backend:

```powershell
python -m uvicorn backend.main:app --reload --port 8002
```

Backend URL:

`http://127.0.0.1:8002`

API documentation:

`http://127.0.0.1:8002/docs`

### 3. Frontend Setup

Open another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open the local URL displayed by Vite. The default is:

`http://localhost:5173`

## Security

- Environment files and API secrets must not be committed.
- Database files are excluded from Git.
- Protected application features require authentication.
- Passwords are securely hashed.
- JWT signing uses an environment-based secret.
- Public shipment tracking returns limited shipment information.

## Important Notes

- Shipping rates are simulated demonstration data and are not live carrier quotations.
- The AI Assistant currently uses rule-based application logic.
- E-Way Bill information is for demonstration purposes and is not an official government-generated document.
- Back up the database before running migration scripts.
- Do not run demo data or migration scripts against production databases.

## Project Purpose

The objective of SMARTLOGIX is to bring shipment operations, logistics management, tracking, financial records, and business analytics together in one platform.

## Author

**Vaishnavi**

SMARTLOGIX â€“ Global Shipping Intelligence

---

*Developed as a hands-on logistics technology and application project.*

