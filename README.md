# Pharma Inventory Management System

A local pharmacy drug inventory web application built with Python Flask, SQLite3, HTML, CSS and JavaScript.

## Features included

- Public dashboard with exact available stock quantities.
- Public medicine catalogue with search and category filters.
- Medicine detail pages showing available batches.
- Administrator login.
- Add, edit and archive medicine records.
- Track multiple batches for each medicine.
- Record batch expiry dates, received quantities, reorder levels and prices.
- Stock adjustment with stock movement history.
- Dashboard indicators for low stock, near expiry and expired stock.
- Administrator audit log.
- Change administrator password.
- Basic CSRF protection on POST forms.

## Requirements

- Python 3.10 or newer
- pip

## Run on Windows

1. Extract the ZIP file.
2. Open the extracted `pharmacy_inventory` folder.
3. Open Command Prompt or PowerShell in that folder.
4. Create a virtual environment:

   ```powershell
   python -m venv venv
   ```

5. Activate it:

   ```powershell
   .\\venv\\Scripts\\activate
   ```

6. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

7. Start the application:

   ```powershell
   python app.py
   ```

8. Open this address in your browser:

   http://127.0.0.1:5000

The SQLite database (`pharmacy.db`) is created automatically the first time the app starts.

## First administrator login

- Username: `admin`
- Password: `ChangeMe123!`

**Immediately sign in and use Admin > Change password to set a strong private password.**

## Important notes

- This is a development starter application, not yet a validated production pharmacy system.
- It runs locally on your PC by default. Other people cannot access it unless you deliberately configure network access or hosting.
- Do not use the Flask development server for public production hosting.
- Before deployment, set a strong random `SECRET_KEY` environment variable and use a production WSGI server with HTTPS.
- Public pages show medicine names, categories, batch expiry dates and exact available quantities. Purchase and selling prices are only available to administrators.
- Expired batches are excluded from public available-quantity totals. The application flags expired batches with remaining stock for administrator review.
- Stock adjustment is a manual administrative adjustment. A complete sales/dispensing workflow, supplier management interface, barcode scanning, PDF/Excel exports, automated backups, and advanced roles are future enhancements.
- Back up `pharmacy.db` regularly. For a live pharmacy, have a qualified professional validate workflows, security, data protection and applicable regulatory requirements.

## Resetting the local database

Stop the application and make a copy of `pharmacy.db` before deleting it. Deleting the database removes all locally stored records. Restarting `python app.py` creates a fresh database and default admin account.
