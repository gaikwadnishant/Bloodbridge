# BloodBridge Backend (Flask)

## Setup

1. Create and activate a virtual environment (recommended)
```bash
python -m venv .venv
. .venv/Scripts/activate  # Windows PowerShell
```

2. Install dependencies
```bash
pip install -r requirements.txt
```

3. Run the server
```bash
python run.py
```

The API will start at http://localhost:5000. Frontend HTML files in this folder will call the API via relative paths like `/api/...`.

## Free Deployment (Recommended): PythonAnywhere (no card)
This project serves the HTML pages directly from Flask, so you can deploy it as **one Flask web app**.

1. Create a free account on PythonAnywhere.
2. Upload this project (zip upload) **or** push to GitHub and `git clone` it on PythonAnywhere.
3. Create a new web app:
   - Web tab → **Add a new web app**
   - Choose **Manual configuration**
   - Choose a Python version (3.11+)
4. Create a virtualenv on PythonAnywhere and install dependencies:
   - `pip install -r requirements.txt`
5. Configure WSGI:
   - Point your WSGI file to use `wsgi.py` (this repo includes it).
6. Set environment variables (Web tab → Environment variables, or inside WSGI):
   - `SECRET_KEY`: required for security
   - `ADMIN_EMAIL`, `ADMIN_PASSWORD`: to create the first admin account (only seeds if provided)
   - Optional: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM`
   - Optional: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`
   - Optional: `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`
7. Reload the web app.

Notes:
- SQLite will be stored in the Flask `instance/` folder by default.
- Uploaded images are saved to the `uploads/` folder.

## API Overview
- POST `/api/auth/register`  JSON: { name, email, contact, username, password }
- POST `/api/auth/login`     JSON: { username, password }
- POST `/api/donors`         FormData or JSON with donor fields
- GET  `/api/donors/search`  Query: blood_group, state, [district], [city]
- POST `/api/contact`        JSON: { firstName, lastName, email, phone, subject, message }

## Database
- SQLite file `bloodbridge.db` is created automatically on first run.

## Notes
- Passwords are stored as hashes using Werkzeug.
- CORS is enabled for local usage.
- The HTML files `Home.html`, `Registration.html`, `BloodDonorRegistration.html`, `FindABloodDonor.html`, and `contact.html` are already wired to these endpoints.
