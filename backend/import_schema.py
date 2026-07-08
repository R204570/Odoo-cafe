import psycopg2

# Read SQL file
with open('../database/init_database.sql', 'r') as f:
    sql_content = f.read()

# Connect to database
conn = psycopg2.connect(user='postgres', password='Admin@123', host='localhost', port='5432', database='cafe_db')
conn.autocommit = True
cursor = conn.cursor()

# Create extensions and schema first
try:
    cursor.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')
    cursor.execute('CREATE EXTENSION IF NOT EXISTS "pgcrypto"')
    cursor.execute('CREATE EXTENSION IF NOT EXISTS "citext"')
    cursor.execute('CREATE EXTENSION IF NOT EXISTS "hstore"')
    print('Extensions created')
except Exception as e:
    print(f'Extension error: {e}')

try:
    cursor.execute('CREATE SCHEMA IF NOT EXISTS cafe_schema')
    print('Schema created')
except Exception as e:
    print(f'Schema error: {e}')

# Split by semicolon and execute each statement, with retry logic
statements = sql_content.split(';')
executed = set()
failed = []

# Try multiple passes to handle dependencies
for pass_num in range(3):
    retry_statements = []
    for i, statement in enumerate(statements):
        if i in executed:
            continue
        statement = statement.strip()
        if statement and not statement.startswith('--'):
            # Skip already handled statements
            if any(x in statement for x in ['CREATE DATABASE', '\\c CAFE', 'CREATE EXTENSION', 'CREATE SCHEMA IF NOT EXISTS cafe_schema', 'SET search_path', 'ALTER ROLE']):
                continue
            try:
                cursor.execute(statement)
                executed.add(i)
            except Exception as e:
                if 'already exists' in str(e):
                    executed.add(i)
                else:
                    retry_statements.append((i, statement))
    
    if not retry_statements:
        break
    statements_with_index = retry_statements

print(f'Database schema setup complete - executed {len(executed)} statements')
cursor.close()
conn.close()
