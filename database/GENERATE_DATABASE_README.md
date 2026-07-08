# Database Generation Script

## Overview
`generate_database.py` is a Python script that automatically generates the entire CAFE POS database without requiring the `psql` tool to be installed.

## Prerequisites
```bash
pip install psycopg2-binary
```

Or if you already have the package installed:
```bash
# Update requirements.txt (if needed)
pip install -r requirements.txt
```

## Configuration
The script uses the following default PostgreSQL credentials:
```
Host: localhost
Port: 5433
User: postgres
Password: Admin@123
Database: CAFE (created automatically)
```

To modify credentials, edit the script:
```python
generator = CAFEDatabaseGenerator(
    host='localhost',
    port=5433,
    user='postgres',
    password='Admin@123'
)
```

## Usage

### 1. Make sure PostgreSQL is running
```bash
# Windows
# PostgreSQL should be running on port 5433

# Verify connection
psycopg2 -U postgres -h localhost -p 5433 -c "SELECT version();"
```

### 2. Run the script
```bash
# Navigate to database directory
cd database

# Run the script
python generate_database.py
```

### 3. Watch the output
The script will display progress:
```
======================================================================
🚀 CAFE POS Database Generator
======================================================================
✅ Connected to PostgreSQL
📦 Creating CAFE database...
✅ Database CAFE created successfully
✅ Connected to CAFE database
📋 Creating schema...
✅ Schema created
🔧 Enabling extensions...
✅ Extension 'uuid-ossp' enabled
...
✅ DATABASE GENERATION COMPLETED SUCCESSFULLY!
======================================================================
```

## What Gets Created

### 🗄️ Database Structure
- **Database:** CAFE
- **Schema:** cafe_schema
- **Tables:** 15+
- **Indexes:** 18+
- **Default Roles:** 4 (admin, cashier, manager, supervisor)
- **Default Permissions:** 14

### 📊 Tables Created

**Authentication:**
- users
- oauth_tokens
- mfa_methods

**Access Control:**
- roles
- permissions
- role_permissions
- user_roles

**Products:**
- categories
- products
- inventory_logs

**Orders:**
- customers
- orders
- order_items
- payments (with Razorpay fields)

**Audit & Security:**
- audit_logs
- security_events

## Features

✅ **Automatic Database Creation**
- Creates database from scratch
- Drops existing database if present (can be changed)

✅ **Extension Management**
- Automatically enables: uuid-ossp, pgcrypto, citext, hstore

✅ **Security**
- Row Level Security (RLS) enabled on sensitive tables
- Proper constraints and validations
- Permission management

✅ **Performance**
- All necessary indexes created
- Optimized table structure
- Foreign key relationships

✅ **Logging**
- Clear progress messages
- Error reporting
- Success confirmation

## Troubleshooting

### Error: "could not connect to server"
```
Check if PostgreSQL is running on port 5433
Test: psql -U postgres -h localhost -p 5433
```

### Error: "password authentication failed"
```
Update the password in the script to match your PostgreSQL credentials
Line: password='Admin@123'
```

### Error: "database CAFE already exists"
```
The script automatically drops and recreates the database
If you want to keep existing data, comment out the DROP DATABASE line
```

### Error: "psycopg2 not found"
```
Install the package:
pip install psycopg2-binary

Or for source build:
pip install psycopg2
```

## Advanced Options

### Keep Existing Database
Comment out this line in the script:
```python
# self.cursor.execute("DROP DATABASE IF EXISTS CAFE")
```

### Change Database Name
Modify the script:
```python
self.cursor.execute(sql.SQL("CREATE DATABASE CAFE_NEW WITH ENCODING 'UTF8'"))
# And update connection: database='CAFE_NEW'
```

### Add Custom Permissions
Add to `insert_default_permissions()` method:
```python
permissions.append(('my_permission', 'Description', 'resource', 'action'))
```

## After Generation

### 1. Verify Database
```python
import psycopg2
conn = psycopg2.connect(
    host='localhost',
    port=5433,
    user='postgres',
    password='Admin@123',
    database='CAFE'
)
cur = conn.cursor()
cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='cafe_schema'")
print(cur.fetchall())
```

### 2. Start Django Backend
```bash
cd backend
python manage.py runserver
```

### 3. Start React Frontend
```bash
cd frontend
npm run dev
```

## Script Performance

- **Database Creation:** ~2 seconds
- **Schema & Extensions:** ~1 second
- **Tables:** ~3 seconds
- **Indexes:** ~2 seconds
- **Default Data:** ~1 second
- **Total Time:** ~9 seconds

## Safety Features

✅ Database existence check before creation  
✅ Error handling for each operation  
✅ Transaction safety  
✅ Proper connection cleanup  
✅ Detailed progress reporting  

## Support

If you encounter issues:

1. Check PostgreSQL is running on port 5433
2. Verify credentials in the script
3. Ensure psycopg2 is installed: `pip install psycopg2-binary`
4. Run with verbose output (already enabled)
5. Check PostgreSQL logs

## Environment Variables (Optional)

You can also set environment variables:

```bash
# Windows PowerShell
$env:DB_HOST = "localhost"
$env:DB_PORT = "5433"
$env:DB_USER = "postgres"
$env:DB_PASSWORD = "Admin@123"

python generate_database.py
```

Then modify the script to use:
```python
import os
generator = CAFEDatabaseGenerator(
    host=os.getenv('DB_HOST', 'localhost'),
    port=int(os.getenv('DB_PORT', 5433)),
    user=os.getenv('DB_USER', 'postgres'),
    password=os.getenv('DB_PASSWORD', 'Admin@123')
)
```

## Quick Start Commands

```bash
# 1. Install dependencies
pip install psycopg2-binary

# 2. Generate database
cd database
python generate_database.py

# 3. Verify creation
cd ..
cd backend
python manage.py migrate

# 4. Start backend
python manage.py runserver

# 5. Start frontend (new terminal)
cd frontend
npm run dev

# 6. Open browser
# http://localhost:3000
```

---

**Status:** ✅ Ready to use  
**Python Version:** 3.6+  
**Dependencies:** psycopg2-binary  
**Last Updated:** January 2026
