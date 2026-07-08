-- PostgreSQL Database Initialization Script for CAFE POS System
-- Database Name: CAFE
-- Security-by-Design Approach
-- Version: 1.0

-- Create DATABASE
CREATE DATABASE CAFE
  WITH ENCODING 'UTF8'
  LOCALE 'en_US.UTF-8';

-- Connect to the database
\c CAFE;

-- Enable essential extensions for security and performance
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "citext";
CREATE EXTENSION IF NOT EXISTS "hstore";

-- Create SCHEMA
CREATE SCHEMA IF NOT EXISTS cafe_schema;

-- Set search path
ALTER ROLE postgres SET search_path = cafe_schema, public;

-- ============================================================================
-- TABLES: User Management & Authentication (OAuth 2.0 / OIDC)
-- ============================================================================

-- Users Table (with encryption support)
CREATE TABLE cafe_schema.users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    username CITEXT UNIQUE NOT NULL,
    email CITEXT UNIQUE NOT NULL,
    first_name VARCHAR(150),
    last_name VARCHAR(150),
    password_hash VARCHAR(255) NOT NULL, -- Hashed with PBKDF2 or bcrypt
    is_active BOOLEAN DEFAULT TRUE,
    is_staff BOOLEAN DEFAULT FALSE,
    is_kitchen_staff BOOLEAN DEFAULT FALSE,
    is_superuser BOOLEAN DEFAULT FALSE,
    last_login TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT email_format CHECK (email ~ '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}$')
);

-- OAuth Tokens Table (for OAuth 2.0)
CREATE TABLE cafe_schema.oauth_tokens (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES cafe_schema.users(id) ON DELETE CASCADE,
    access_token VARCHAR(500) UNIQUE NOT NULL,
    refresh_token VARCHAR(500) UNIQUE NOT NULL,
    token_type VARCHAR(50) DEFAULT 'Bearer',
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    is_revoked BOOLEAN DEFAULT FALSE
);

-- MFA Methods Table (Multi-Factor Authentication)
CREATE TABLE cafe_schema.mfa_methods (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES cafe_schema.users(id) ON DELETE CASCADE,
    method_type VARCHAR(50) NOT NULL, -- 'totp', 'sms', 'email'
    secret_key VARCHAR(255) NOT NULL, -- Encrypted
    is_verified BOOLEAN DEFAULT FALSE,
    is_primary BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, method_type, is_primary)
);

-- ============================================================================
-- TABLES: Role-Based Access Control (RBAC)
-- ============================================================================

CREATE TABLE cafe_schema.roles (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(100) UNIQUE NOT NULL,
    description TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE cafe_schema.permissions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(100) UNIQUE NOT NULL,
    description TEXT,
    resource VARCHAR(100) NOT NULL, -- 'products', 'orders', 'customers', etc.
    action VARCHAR(50) NOT NULL, -- 'create', 'read', 'update', 'delete'
    UNIQUE(resource, action)
);

CREATE TABLE cafe_schema.role_permissions (
    role_id UUID REFERENCES cafe_schema.roles(id) ON DELETE CASCADE,
    permission_id UUID REFERENCES cafe_schema.permissions(id) ON DELETE CASCADE,
    PRIMARY KEY (role_id, permission_id)
);

CREATE TABLE cafe_schema.user_roles (
    user_id UUID REFERENCES cafe_schema.users(id) ON DELETE CASCADE,
    role_id UUID REFERENCES cafe_schema.roles(id) ON DELETE CASCADE,
    assigned_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, role_id)
);

-- ============================================================================
-- TABLES: Products & Inventory
-- ============================================================================

CREATE TABLE cafe_schema.categories (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(255) NOT NULL,
    description TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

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
);

CREATE TABLE cafe_schema.inventory_logs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    product_id UUID NOT NULL REFERENCES cafe_schema.products(id) ON DELETE CASCADE,
    quantity_change INTEGER NOT NULL,
    reason VARCHAR(100) NOT NULL, -- 'sale', 'purchase', 'adjustment', 'waste'
    reference_id VARCHAR(100),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_by UUID REFERENCES cafe_schema.users(id)
);

-- ============================================================================
-- TABLES: Customers & Orders
-- ============================================================================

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
);

CREATE TABLE cafe_schema.orders (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    order_number VARCHAR(50) UNIQUE NOT NULL,
    customer_id UUID REFERENCES cafe_schema.customers(id) ON DELETE SET NULL,
    user_id UUID NOT NULL REFERENCES cafe_schema.users(id),
    order_date TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    status VARCHAR(50) DEFAULT 'pending', -- 'pending', 'completed', 'cancelled', 'refunded'
    subtotal NUMERIC(12, 2) DEFAULT 0,
    tax NUMERIC(12, 2) DEFAULT 0,
    discount NUMERIC(12, 2) DEFAULT 0,
    total NUMERIC(12, 2) DEFAULT 0,
    payment_method VARCHAR(50), -- 'cash', 'card', 'mobile', 'check'
    notes TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT total_non_negative CHECK (total >= 0)
);

CREATE TABLE cafe_schema.order_items (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    order_id UUID NOT NULL REFERENCES cafe_schema.orders(id) ON DELETE CASCADE,
    product_id UUID NOT NULL REFERENCES cafe_schema.products(id),
    quantity INTEGER NOT NULL,
    unit_price NUMERIC(10, 2) NOT NULL,
    subtotal NUMERIC(12, 2) NOT NULL,
    CONSTRAINT quantity_positive CHECK (quantity > 0)
);

CREATE TABLE cafe_schema.payments (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    order_id UUID NOT NULL REFERENCES cafe_schema.orders(id) ON DELETE CASCADE,
    amount NUMERIC(12, 2) NOT NULL,
    payment_method VARCHAR(50) NOT NULL,
    status VARCHAR(50) DEFAULT 'pending', -- 'pending', 'completed', 'failed', 'refunded'
    transaction_ref VARCHAR(255),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT amount_positive CHECK (amount > 0)
);

-- ============================================================================
-- TABLES: Audit & Security Logging
-- ============================================================================

CREATE TABLE cafe_schema.audit_logs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID REFERENCES cafe_schema.users(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL,
    resource_type VARCHAR(100) NOT NULL, -- 'product', 'order', 'user', etc.
    resource_id VARCHAR(100),
    old_values HSTORE,
    new_values HSTORE,
    ip_address INET,
    user_agent TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE cafe_schema.security_events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    event_type VARCHAR(100) NOT NULL, -- 'login_attempt', 'permission_denied', 'data_breach', etc.
    user_id UUID REFERENCES cafe_schema.users(id) ON DELETE SET NULL,
    severity VARCHAR(50) NOT NULL, -- 'low', 'medium', 'high', 'critical'
    description TEXT,
    ip_address INET,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- INDEXES for Performance
-- ============================================================================

CREATE INDEX idx_users_email ON cafe_schema.users(email);
CREATE INDEX idx_users_username ON cafe_schema.users(username);
CREATE INDEX idx_oauth_tokens_user_id ON cafe_schema.oauth_tokens(user_id);
CREATE INDEX idx_oauth_tokens_access_token ON cafe_schema.oauth_tokens(access_token);
CREATE INDEX idx_products_category_id ON cafe_schema.products(category_id);
CREATE INDEX idx_products_sku ON cafe_schema.products(sku);
CREATE INDEX idx_orders_customer_id ON cafe_schema.orders(customer_id);
CREATE INDEX idx_orders_user_id ON cafe_schema.orders(user_id);
CREATE INDEX idx_orders_status ON cafe_schema.orders(status);
CREATE INDEX idx_orders_order_date ON cafe_schema.orders(order_date);
CREATE INDEX idx_order_items_order_id ON cafe_schema.order_items(order_id);
CREATE INDEX idx_order_items_product_id ON cafe_schema.order_items(product_id);
CREATE INDEX idx_payments_order_id ON cafe_schema.payments(order_id);
CREATE INDEX idx_payments_status ON cafe_schema.payments(status);
CREATE INDEX idx_audit_logs_user_id ON cafe_schema.audit_logs(user_id);
CREATE INDEX idx_audit_logs_created_at ON cafe_schema.audit_logs(created_at);
CREATE INDEX idx_security_events_user_id ON cafe_schema.security_events(user_id);
CREATE INDEX idx_security_events_created_at ON cafe_schema.security_events(created_at);

-- ============================================================================
-- INSERT Default Roles
-- ============================================================================

INSERT INTO cafe_schema.roles (id, name, description) VALUES
(uuid_generate_v4(), 'admin', 'Administrator with full access'),
(uuid_generate_v4(), 'cashier', 'Cashier can process sales'),
(uuid_generate_v4(), 'manager', 'Manager with reporting access'),
(uuid_generate_v4(), 'supervisor', 'Supervisor with inventory management');

-- ============================================================================
-- INSERT Default Permissions
-- ============================================================================

INSERT INTO cafe_schema.permissions (id, name, description, resource, action) VALUES
(uuid_generate_v4(), 'create_product', 'Create new products', 'products', 'create'),
(uuid_generate_v4(), 'read_product', 'View products', 'products', 'read'),
(uuid_generate_v4(), 'update_product', 'Update products', 'products', 'update'),
(uuid_generate_v4(), 'delete_product', 'Delete products', 'products', 'delete'),
(uuid_generate_v4(), 'create_order', 'Create new orders', 'orders', 'create'),
(uuid_generate_v4(), 'read_order', 'View orders', 'orders', 'read'),
(uuid_generate_v4(), 'update_order', 'Update orders', 'orders', 'update'),
(uuid_generate_v4(), 'delete_order', 'Delete orders', 'orders', 'delete'),
(uuid_generate_v4(), 'create_user', 'Create new users', 'users', 'create'),
(uuid_generate_v4(), 'read_user', 'View users', 'users', 'read'),
(uuid_generate_v4(), 'update_user', 'Update users', 'users', 'update'),
(uuid_generate_v4(), 'delete_user', 'Delete users', 'users', 'delete'),
(uuid_generate_v4(), 'view_reports', 'View analytics and reports', 'reports', 'read'),
(uuid_generate_v4(), 'manage_inventory', 'Manage inventory', 'inventory', 'update');

-- ============================================================================
-- GRANT PERMISSIONS to users
-- ============================================================================

ALTER DEFAULT PRIVILEGES IN SCHEMA cafe_schema GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO postgres;
ALTER DEFAULT PRIVILEGES IN SCHEMA cafe_schema GRANT USAGE, SELECT ON SEQUENCES TO postgres;

GRANT CONNECT ON DATABASE CAFE TO postgres;
GRANT USAGE ON SCHEMA cafe_schema TO postgres;
GRANT ALL ON ALL TABLES IN SCHEMA cafe_schema TO postgres;
GRANT ALL ON ALL SEQUENCES IN SCHEMA cafe_schema TO postgres;

-- ============================================================================
-- ENABLE ROW LEVEL SECURITY (RLS) for multi-tenancy support
-- ============================================================================

ALTER TABLE cafe_schema.orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE cafe_schema.customers ENABLE ROW LEVEL SECURITY;
ALTER TABLE cafe_schema.audit_logs ENABLE ROW LEVEL SECURITY;

-- Commit transaction
COMMIT;

-- Display confirmation
\echo '======================================================================'
\echo 'CAFE POS Database initialized successfully!'
\echo 'Database: CAFE'
\echo 'Schema: cafe_schema'
\echo '======================================================================'
