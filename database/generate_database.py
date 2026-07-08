"""
CAFE POS Database Generator
Automated Python script to create the entire database structure
No psql tool required - uses psycopg2 directly

Run: python generate_database.py
"""

import psycopg2
from psycopg2 import sql
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
import sys
import time
from uuid import uuid4

class CAFEDatabaseGenerator:
    def __init__(self, host='localhost', port=5432, user='postgres', password='Admin@123'):
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.connection = None
        self.cursor = None
        
    def connect_to_postgres(self):
        """Connect to PostgreSQL default database"""
        try:
            # Use 127.0.0.1 instead of localhost to avoid IPv6 issues on Windows
            self.connection = psycopg2.connect(
                host='127.0.0.1',
                port=self.port,
                user=self.user,
                password=self.password,
                database='postgres'
            )
            self.connection.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
            self.cursor = self.connection.cursor()
            print("✅ Connected to PostgreSQL")
            return True
        except Exception as e:
            print(f"❌ Error connecting to PostgreSQL: {e}")
            return False
    
    def connect_to_cafe_db(self):
        """Connect to CAFE database"""
        try:
            # Use 127.0.0.1 instead of localhost to avoid IPv6 issues on Windows
            self.connection = psycopg2.connect(
                host='127.0.0.1',
                port=self.port,
                user=self.user,
                password=self.password,
                database='CAFE'
            )
            self.cursor = self.connection.cursor()
            print("✅ Connected to CAFE database")
            return True
        except Exception as e:
            print(f"⚠️  Note: {e}")
            return False
    
    def database_exists(self, db_name):
        """Check if database exists"""
        try:
            query = "SELECT 1 FROM pg_database WHERE datname = %s"
            self.cursor.execute(query, (db_name,))
            return self.cursor.fetchone() is not None
        except Exception as e:
            print(f"❌ Error checking database: {e}")
            return False
    
    def create_database(self):
        """Create CAFE database"""
        print("\n📦 Creating CAFE database...")
        try:
            # First, check and drop existing connections to CAFE database
            try:
                self.cursor.execute("""
                    SELECT pg_terminate_backend(pg_stat_activity.pid)
                    FROM pg_stat_activity
                    WHERE datname = 'CAFE'
                    AND pid <> pg_backend_pid()
                """)
                self.connection.commit()
            except Exception as e:
                print(f"⚠️  Could not terminate existing connections: {e}")
            
            # Drop databases with both variations
            try:
                self.cursor.execute('DROP DATABASE IF EXISTS "CAFE"')
                self.connection.commit()
            except Exception as e:
                print(f"⚠️  Drop CAFE: {e}")
            
            try:
                self.cursor.execute("DROP DATABASE IF EXISTS cafe")
                self.connection.commit()
            except Exception as e:
                print(f"⚠️  Drop cafe: {e}")
            
            print("✅ Dropped existing databases (if any)")
            
            # Create with quoted identifier to preserve uppercase
            create_sql = 'CREATE DATABASE "CAFE" WITH ENCODING \'UTF8\''
            print(f"   Executing: {create_sql}")
            try:
                self.cursor.execute(create_sql)
                self.connection.commit()
                print("✅ Database CAFE created successfully")
                return True
            except Exception as e:
                print(f"   Error: {e}")
                print(f"   Trying with template0...")
                try:
                    self.cursor.execute('CREATE DATABASE "CAFE" WITH ENCODING \'UTF8\' TEMPLATE template0')
                    self.connection.commit()
                    print("✅ Database CAFE created successfully (with template0)")
                    return True
                except Exception as e2:
                    print(f"❌ Error creating database: {e2}")
                    return False
                
        except Exception as e:
            print(f"❌ Error creating database: {e}")
            return False
    
    def enable_extensions(self):
        """Enable required PostgreSQL extensions"""
        print("\n🔧 Enabling extensions...")
        extensions = ['uuid-ossp', 'pgcrypto', 'citext', 'hstore']
        
        for ext in extensions:
            try:
                self.cursor.execute(sql.SQL("CREATE EXTENSION IF NOT EXISTS {}").format(
                    sql.Identifier(ext)
                ))
                print(f"✅ Extension '{ext}' enabled")
            except Exception as e:
                print(f"⚠️  Extension '{ext}': {e}")
        
        return True
    
    def create_schema(self):
        """Create cafe_schema"""
        print("\n📋 Creating schema...")
        try:
            self.cursor.execute("CREATE SCHEMA IF NOT EXISTS cafe_schema")
            self.cursor.execute("ALTER ROLE postgres SET search_path = cafe_schema, public")
            print("✅ Schema created")
            return True
        except Exception as e:
            print(f"❌ Error creating schema: {e}")
            return False
    
    def create_users_table(self):
        """Create users table"""
        print("\n👥 Creating users table...")
        try:
            self.cursor.execute("""
                CREATE TABLE cafe_schema.users (
                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    username CITEXT UNIQUE NOT NULL,
                    email CITEXT UNIQUE NOT NULL,
                    first_name VARCHAR(150),
                    last_name VARCHAR(150),
                    password_hash VARCHAR(255) NOT NULL,
                    is_active BOOLEAN DEFAULT TRUE,
                    is_staff BOOLEAN DEFAULT FALSE,
                    is_superuser BOOLEAN DEFAULT FALSE,
                    last_login TIMESTAMP WITH TIME ZONE,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT email_format CHECK (email ~ '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}$')
                )
            """)
            print("✅ Users table created")
            return True
        except Exception as e:
            print(f"❌ Error: {e}")
            return False
    
    def create_auth_tables(self):
        """Create OAuth and MFA tables"""
        print("\n🔐 Creating authentication tables...")
        try:
            # OAuth Tokens
            self.cursor.execute("""
                CREATE TABLE cafe_schema.oauth_tokens (
                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    user_id UUID NOT NULL REFERENCES cafe_schema.users(id) ON DELETE CASCADE,
                    access_token VARCHAR(500) UNIQUE NOT NULL,
                    refresh_token VARCHAR(500) UNIQUE NOT NULL,
                    token_type VARCHAR(50) DEFAULT 'Bearer',
                    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    is_revoked BOOLEAN DEFAULT FALSE
                )
            """)
            print("✅ OAuth tokens table created")
            
            # MFA Methods
            self.cursor.execute("""
                CREATE TABLE cafe_schema.mfa_methods (
                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    user_id UUID NOT NULL REFERENCES cafe_schema.users(id) ON DELETE CASCADE,
                    method_type VARCHAR(50) NOT NULL,
                    secret_key VARCHAR(255) NOT NULL,
                    is_verified BOOLEAN DEFAULT FALSE,
                    is_primary BOOLEAN DEFAULT FALSE,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(user_id, method_type, is_primary)
                )
            """)
            print("✅ MFA methods table created")
            return True
        except Exception as e:
            print(f"❌ Error: {e}")
            return False
    
    def create_rbac_tables(self):
        """Create RBAC tables (roles and permissions)"""
        print("\n🔒 Creating RBAC tables...")
        try:
            # Roles
            self.cursor.execute("""
                CREATE TABLE cafe_schema.roles (
                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    name VARCHAR(100) UNIQUE NOT NULL,
                    description TEXT,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                )
            """)
            print("✅ Roles table created")
            
            # Permissions
            self.cursor.execute("""
                CREATE TABLE cafe_schema.permissions (
                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    name VARCHAR(100) UNIQUE NOT NULL,
                    description TEXT,
                    resource VARCHAR(100) NOT NULL,
                    action VARCHAR(50) NOT NULL,
                    UNIQUE(resource, action)
                )
            """)
            print("✅ Permissions table created")
            
            # Role Permissions
            self.cursor.execute("""
                CREATE TABLE cafe_schema.role_permissions (
                    role_id UUID REFERENCES cafe_schema.roles(id) ON DELETE CASCADE,
                    permission_id UUID REFERENCES cafe_schema.permissions(id) ON DELETE CASCADE,
                    PRIMARY KEY (role_id, permission_id)
                )
            """)
            print("✅ Role permissions table created")
            
            # User Roles
            self.cursor.execute("""
                CREATE TABLE cafe_schema.user_roles (
                    user_id UUID REFERENCES cafe_schema.users(id) ON DELETE CASCADE,
                    role_id UUID REFERENCES cafe_schema.roles(id) ON DELETE CASCADE,
                    assigned_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (user_id, role_id)
                )
            """)
            print("✅ User roles table created")
            return True
        except Exception as e:
            print(f"❌ Error: {e}")
            return False
    
    def create_product_tables(self):
        """Create product and inventory tables"""
        print("\n📦 Creating product tables...")
        try:
            # Categories
            self.cursor.execute("""
                CREATE TABLE cafe_schema.categories (
                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    name VARCHAR(255) NOT NULL,
                    description TEXT,
                    is_active BOOLEAN DEFAULT TRUE,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                )
            """)
            print("✅ Categories table created")
            
            # Products
            self.cursor.execute("""
                CREATE TABLE cafe_schema.products (
                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    sku VARCHAR(100) UNIQUE NOT NULL,
                    name VARCHAR(255) NOT NULL,
                    description TEXT,
                    category_id UUID REFERENCES cafe_schema.categories(id) ON DELETE SET NULL,
                    price NUMERIC(10, 2) NOT NULL,
                    cost NUMERIC(10, 2),
                    quantity_available INTEGER DEFAULT 0,
                    quantity_reserved INTEGER DEFAULT 0,
                    is_active BOOLEAN DEFAULT TRUE,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT price_positive CHECK (price > 0),
                    CONSTRAINT quantity_non_negative CHECK (quantity_available >= 0)
                )
            """)
            print("✅ Products table created")
            
            # Inventory Logs
            self.cursor.execute("""
                CREATE TABLE cafe_schema.inventory_logs (
                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    product_id UUID NOT NULL REFERENCES cafe_schema.products(id) ON DELETE CASCADE,
                    quantity_change INTEGER NOT NULL,
                    reason VARCHAR(100) NOT NULL,
                    reference_id VARCHAR(100),
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    created_by UUID REFERENCES cafe_schema.users(id)
                )
            """)
            print("✅ Inventory logs table created")
            return True
        except Exception as e:
            print(f"❌ Error: {e}")
            return False
    
    def create_order_tables(self):
        """Create customer and order tables"""
        print("\n📋 Creating order tables...")
        try:
            # Customers
            self.cursor.execute("""
                CREATE TABLE cafe_schema.customers (
                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    phone VARCHAR(20) UNIQUE,
                    email CITEXT UNIQUE,
                    first_name VARCHAR(150),
                    last_name VARCHAR(150),
                    address TEXT,
                    city VARCHAR(100),
                    postal_code VARCHAR(20),
                    country VARCHAR(100),
                    loyalty_points INTEGER DEFAULT 0,
                    is_active BOOLEAN DEFAULT TRUE,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                )
            """)
            print("✅ Customers table created")
            
            # Orders
            self.cursor.execute("""
                CREATE TABLE cafe_schema.orders (
                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    order_number VARCHAR(50) UNIQUE NOT NULL,
                    customer_id UUID REFERENCES cafe_schema.customers(id) ON DELETE SET NULL,
                    user_id UUID NOT NULL REFERENCES cafe_schema.users(id),
                    order_date TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    status VARCHAR(50) DEFAULT 'pending',
                    subtotal NUMERIC(12, 2) DEFAULT 0,
                    tax NUMERIC(12, 2) DEFAULT 0,
                    discount NUMERIC(12, 2) DEFAULT 0,
                    total NUMERIC(12, 2) DEFAULT 0,
                    payment_method VARCHAR(50),
                    notes TEXT,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT total_non_negative CHECK (total >= 0)
                )
            """)
            print("✅ Orders table created")
            
            # Order Items
            self.cursor.execute("""
                CREATE TABLE cafe_schema.order_items (
                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    order_id UUID NOT NULL REFERENCES cafe_schema.orders(id) ON DELETE CASCADE,
                    product_id UUID NOT NULL REFERENCES cafe_schema.products(id),
                    quantity INTEGER NOT NULL,
                    unit_price NUMERIC(10, 2) NOT NULL,
                    subtotal NUMERIC(12, 2) NOT NULL,
                    CONSTRAINT quantity_positive CHECK (quantity > 0)
                )
            """)
            print("✅ Order items table created")
            
            # Payments
            self.cursor.execute("""
                CREATE TABLE cafe_schema.payments (
                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    order_id UUID NOT NULL REFERENCES cafe_schema.orders(id) ON DELETE CASCADE,
                    amount NUMERIC(12, 2) NOT NULL,
                    payment_method VARCHAR(50) NOT NULL,
                    status VARCHAR(50) DEFAULT 'pending',
                    razorpay_order_id VARCHAR(255),
                    razorpay_payment_id VARCHAR(255),
                    razorpay_signature VARCHAR(255),
                    transaction_ref VARCHAR(255),
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT amount_positive CHECK (amount > 0)
                )
            """)
            print("✅ Payments table created")
            return True
        except Exception as e:
            print(f"❌ Error: {e}")
            return False
    
    def create_audit_tables(self):
        """Create audit and security logging tables"""
        print("\n📊 Creating audit tables...")
        try:
            # Audit Logs
            self.cursor.execute("""
                CREATE TABLE cafe_schema.audit_logs (
                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    user_id UUID REFERENCES cafe_schema.users(id) ON DELETE SET NULL,
                    action VARCHAR(100) NOT NULL,
                    resource_type VARCHAR(100) NOT NULL,
                    resource_id VARCHAR(100),
                    old_values HSTORE,
                    new_values HSTORE,
                    ip_address INET,
                    user_agent TEXT,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                )
            """)
            print("✅ Audit logs table created")
            
            # Security Events
            self.cursor.execute("""
                CREATE TABLE cafe_schema.security_events (
                    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
                    event_type VARCHAR(100) NOT NULL,
                    user_id UUID REFERENCES cafe_schema.users(id) ON DELETE SET NULL,
                    severity VARCHAR(50) NOT NULL,
                    description TEXT,
                    ip_address INET,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                )
            """)
            print("✅ Security events table created")
            return True
        except Exception as e:
            print(f"❌ Error: {e}")
            return False
    
    def create_indexes(self):
        """Create database indexes"""
        print("\n⚡ Creating indexes...")
        indexes = [
            ("idx_users_email", "CREATE INDEX idx_users_email ON cafe_schema.users(email)"),
            ("idx_users_username", "CREATE INDEX idx_users_username ON cafe_schema.users(username)"),
            ("idx_oauth_tokens_user_id", "CREATE INDEX idx_oauth_tokens_user_id ON cafe_schema.oauth_tokens(user_id)"),
            ("idx_oauth_tokens_access_token", "CREATE INDEX idx_oauth_tokens_access_token ON cafe_schema.oauth_tokens(access_token)"),
            ("idx_products_category_id", "CREATE INDEX idx_products_category_id ON cafe_schema.products(category_id)"),
            ("idx_products_sku", "CREATE INDEX idx_products_sku ON cafe_schema.products(sku)"),
            ("idx_orders_customer_id", "CREATE INDEX idx_orders_customer_id ON cafe_schema.orders(customer_id)"),
            ("idx_orders_user_id", "CREATE INDEX idx_orders_user_id ON cafe_schema.orders(user_id)"),
            ("idx_orders_status", "CREATE INDEX idx_orders_status ON cafe_schema.orders(status)"),
            ("idx_orders_order_date", "CREATE INDEX idx_orders_order_date ON cafe_schema.orders(order_date)"),
            ("idx_order_items_order_id", "CREATE INDEX idx_order_items_order_id ON cafe_schema.order_items(order_id)"),
            ("idx_order_items_product_id", "CREATE INDEX idx_order_items_product_id ON cafe_schema.order_items(product_id)"),
            ("idx_payments_order_id", "CREATE INDEX idx_payments_order_id ON cafe_schema.payments(order_id)"),
            ("idx_payments_status", "CREATE INDEX idx_payments_status ON cafe_schema.payments(status)"),
            ("idx_audit_logs_user_id", "CREATE INDEX idx_audit_logs_user_id ON cafe_schema.audit_logs(user_id)"),
            ("idx_audit_logs_created_at", "CREATE INDEX idx_audit_logs_created_at ON cafe_schema.audit_logs(created_at)"),
            ("idx_security_events_user_id", "CREATE INDEX idx_security_events_user_id ON cafe_schema.security_events(user_id)"),
            ("idx_security_events_created_at", "CREATE INDEX idx_security_events_created_at ON cafe_schema.security_events(created_at)"),
        ]
        
        for idx_name, idx_query in indexes:
            try:
                self.cursor.execute(idx_query)
                print(f"✅ Index '{idx_name}' created")
            except Exception as e:
                print(f"⚠️  Index '{idx_name}': {e}")
        
        return True
    
    def insert_default_roles(self):
        """Insert default roles"""
        print("\n📌 Inserting default roles...")
        try:
            roles = [
                ('admin', 'Administrator with full access'),
                ('cashier', 'Cashier can process sales'),
                ('manager', 'Manager with reporting access'),
                ('supervisor', 'Supervisor with inventory management'),
            ]
            
            for name, description in roles:
                self.cursor.execute(
                    "INSERT INTO cafe_schema.roles (id, name, description) VALUES (%s, %s, %s)",
                    (str(uuid4()), name, description)
                )
                print(f"✅ Role '{name}' inserted")
            
            return True
        except Exception as e:
            print(f"❌ Error: {e}")
            return False
    
    def insert_default_permissions(self):
        """Insert default permissions"""
        print("\n📌 Inserting default permissions...")
        try:
            permissions = [
                ('create_product', 'Create new products', 'products', 'create'),
                ('read_product', 'View products', 'products', 'read'),
                ('update_product', 'Update products', 'products', 'update'),
                ('delete_product', 'Delete products', 'products', 'delete'),
                ('create_order', 'Create new orders', 'orders', 'create'),
                ('read_order', 'View orders', 'orders', 'read'),
                ('update_order', 'Update orders', 'orders', 'update'),
                ('delete_order', 'Delete orders', 'orders', 'delete'),
                ('create_user', 'Create new users', 'users', 'create'),
                ('read_user', 'View users', 'users', 'read'),
                ('update_user', 'Update users', 'users', 'update'),
                ('delete_user', 'Delete users', 'users', 'delete'),
                ('view_reports', 'View analytics and reports', 'reports', 'read'),
                ('manage_inventory', 'Manage inventory', 'inventory', 'update'),
            ]
            
            for name, description, resource, action in permissions:
                self.cursor.execute(
                    "INSERT INTO cafe_schema.permissions (id, name, description, resource, action) VALUES (%s, %s, %s, %s, %s)",
                    (str(uuid4()), name, description, resource, action)
                )
                print(f"✅ Permission '{name}' inserted")
            
            return True
        except Exception as e:
            print(f"❌ Error: {e}")
            return False
    
    def grant_permissions(self):
        """Grant permissions to user"""
        print("\n🔐 Granting permissions...")
        try:
            self.cursor.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA cafe_schema GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO postgres")
            self.cursor.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA cafe_schema GRANT USAGE, SELECT ON SEQUENCES TO postgres")
            self.cursor.execute('GRANT CONNECT ON DATABASE "CAFE" TO postgres')
            self.cursor.execute("GRANT USAGE ON SCHEMA cafe_schema TO postgres")
            self.cursor.execute("GRANT ALL ON ALL TABLES IN SCHEMA cafe_schema TO postgres")
            self.cursor.execute("GRANT ALL ON ALL SEQUENCES IN SCHEMA cafe_schema TO postgres")
            self.connection.commit()
            print("✅ Permissions granted")
            return True
        except Exception as e:
            print(f"❌ Error: {e}")
            return False
    
    def enable_row_level_security(self):
        """Enable Row Level Security (RLS)"""
        print("\n🔐 Enabling Row Level Security...")
        try:
            tables = ['orders', 'customers', 'audit_logs']
            for table in tables:
                self.cursor.execute(f"ALTER TABLE cafe_schema.{table} ENABLE ROW LEVEL SECURITY")
                print(f"✅ RLS enabled for '{table}' table")
            return True
        except Exception as e:
            print(f"❌ Error: {e}")
            return False
    
    def close_connection(self):
        """Close database connection"""
        if self.cursor:
            self.cursor.close()
        if self.connection:
            self.connection.close()
        print("\n✅ Connection closed")
    
    def run(self):
        """Run the complete database generation"""
        print("=" * 70)
        print("🚀 CAFE POS Database Generator")
        print("=" * 70)
        
        # Connect to PostgreSQL
        if not self.connect_to_postgres():
            return False
        
        # Create database
        if not self.create_database():
            self.close_connection()
            return False
        
        # Close and reconnect to CAFE database
        self.close_connection()
        time.sleep(3)  # Increased wait time for database to be fully created
        
        # Retry connection with better error handling
        max_retries = 3
        for attempt in range(max_retries):
            if self.connect_to_cafe_db():
                break
            if attempt < max_retries - 1:
                print(f"⏳ Retry {attempt + 1}/{max_retries - 1}... waiting 2 seconds")
                time.sleep(2)
        else:
            print("❌ Failed to connect to CAFE database after retries")
            return False
        
        # Create schema and enable extensions
        if not self.create_schema():
            self.close_connection()
            return False
        
        if not self.enable_extensions():
            self.close_connection()
            return False
        
        # Create all tables
        if not self.create_users_table():
            self.close_connection()
            return False
        
        if not self.create_auth_tables():
            self.close_connection()
            return False
        
        if not self.create_rbac_tables():
            self.close_connection()
            return False
        
        if not self.create_product_tables():
            self.close_connection()
            return False
        
        if not self.create_order_tables():
            self.close_connection()
            return False
        
        if not self.create_audit_tables():
            self.close_connection()
            return False
        
        # Create indexes
        if not self.create_indexes():
            self.close_connection()
            return False
        
        # Insert default data
        if not self.insert_default_roles():
            self.close_connection()
            return False
        
        if not self.insert_default_permissions():
            self.close_connection()
            return False
        
        # Grant permissions
        if not self.grant_permissions():
            self.close_connection()
            return False
        
        # Enable RLS
        if not self.enable_row_level_security():
            self.close_connection()
            return False
        
        # Close connection
        self.close_connection()
        
        # Success message
        print("\n" + "=" * 70)
        print("✅ DATABASE GENERATION COMPLETED SUCCESSFULLY!")
        print("=" * 70)
        print("\nDatabase: CAFE")
        print("Schema: cafe_schema")
        print("Host: localhost")
        print("Port: 5433")
        print("User: postgres")
        print("\n📋 Tables created: 15+")
        print("🔒 Roles created: 4")
        print("📌 Permissions created: 14")
        print("⚡ Indexes created: 18+")
        print("\n🎉 Your database is ready to use!")
        print("=" * 70)
        
        return True


def main():
    """Main function"""
    print("\n📌 Database Configuration:")
    print("   Host: localhost")
    print("   Port: 5433")
    print("   User: postgres")
    print("   Database: CAFE")
    
    # Create generator
    generator = CAFEDatabaseGenerator(
        host='localhost',
        port=5433,
        user='postgres',
        password='Admin@123'
    )
    
    # Run generation
    success = generator.run()
    
    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()
