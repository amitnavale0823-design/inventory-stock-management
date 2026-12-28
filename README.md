# Inventory and Stock Management System

A Flask and MySQL web application for managing suppliers, products,
stock movements and inventory reports.

## Features

- Secure login with admin and staff roles
- Hashed passwords and Flask sessions
- Supplier list, add, edit and delete
- Product list, add, edit, delete and search
- Stock In / Out with locked database updates
- Transaction history
- Low-stock alerts
- Stock, purchase and sales reports
- Date filters and CSV exports
- Responsive Bootstrap interface with a navy and blue theme

## Technologies

- Python 3
- Flask
- MySQL
- mysql-connector-python
- python-dotenv
- Werkzeug
- Bootstrap 5
- Bootstrap Icons
- Chart.js

## Team Members

- Hemanth N
- Abhishek D K
- Tejas G V
- Amit M Navale

## Windows Setup

### 1. Open the project

Open PowerShell in the `inventory-system` folder.

### 2. Create and activate a virtual environment

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks script activation, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 3. Install requirements

```powershell
python -m pip install -r requirements.txt
```

### 4. Create the database and tables

Make sure MySQL is running and the `mysql` command is available.

```powershell
Get-Content .\schema.sql | mysql -u root -p
```

Enter your local MySQL password when prompted.

Alternatively, open `schema.sql` in MySQL Workbench and run it.

### 5. Fill in `.env`

Create a file named `.env` in the project folder. Use your own local
MySQL details and a newly generated Flask secret key:

```env
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=inventory_db
SECRET_KEY=replace_with_a_random_secret_key
```

Generate a random secret key with:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

Copy the generated value into `SECRET_KEY`. Never commit `.env`.

### 6. Create the first admin

```powershell
python create_admin.py
```

Enter a username and password when prompted. The script creates the
first admin account with a hashed password.

### 7. Start the application

```powershell
python app.py
```

Open:

```text
http://127.0.0.1:5000
```
