-- DDL MySQL KantinSkuy (dibuat otomatis dari app/models.py)
-- Disarankan memakai: flask db migrate && flask db upgrade. Berkas ini hanya referensi.
CREATE DATABASE IF NOT EXISTS kantinskuy_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE kantinskuy_db;

CREATE TABLE categories (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	name VARCHAR(50) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


CREATE TABLE users (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	name VARCHAR(100) NOT NULL, 
	email VARCHAR(120), 
	nim VARCHAR(20), 
	password_hash VARCHAR(255) NOT NULL, 
	`role` VARCHAR(20) NOT NULL, 
	is_active BOOL NOT NULL DEFAULT true, 
	deleted_at DATETIME, 
	created_at DATETIME NOT NULL DEFAULT now(), 
	updated_at DATETIME NOT NULL DEFAULT now(), 
	PRIMARY KEY (id), 
	CONSTRAINT ck_users_email_or_nim CHECK (email IS NOT NULL OR nim IS NOT NULL OR deleted_at IS NOT NULL), 
	UNIQUE (email), 
	UNIQUE (nim)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_users_role_active ON users (`role`, is_active);

CREATE TABLE password_reset_tokens (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	token_hash VARCHAR(64) NOT NULL, 
	expires_at DATETIME NOT NULL, 
	used_at DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	UNIQUE (token_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_password_reset_tokens_user_id ON password_reset_tokens (user_id);

CREATE TABLE tenants (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	location VARCHAR(150), 
	description VARCHAR(255), 
	is_open BOOL NOT NULL DEFAULT false, 
	created_at DATETIME NOT NULL DEFAULT now(), 
	updated_at DATETIME NOT NULL DEFAULT now(), 
	PRIMARY KEY (id), 
	UNIQUE (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;


CREATE TABLE menus (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	tenant_id INTEGER NOT NULL, 
	category_id INTEGER, 
	name VARCHAR(100) NOT NULL, 
	price NUMERIC(12, 2) NOT NULL, 
	description VARCHAR(255), 
	photo VARCHAR(255), 
	is_available BOOL NOT NULL DEFAULT true, 
	deleted_at DATETIME, 
	created_at DATETIME NOT NULL DEFAULT now(), 
	updated_at DATETIME NOT NULL DEFAULT now(), 
	PRIMARY KEY (id), 
	CONSTRAINT ck_menus_price_nonneg CHECK (price >= 0), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE CASCADE, 
	FOREIGN KEY(category_id) REFERENCES categories (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_menus_category_id ON menus (category_id);
CREATE INDEX ix_menus_name ON menus (name);
CREATE INDEX ix_menus_tenant_available ON menus (tenant_id, is_available);

CREATE TABLE pickup_slots (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	tenant_id INTEGER NOT NULL, 
	start_time TIME NOT NULL, 
	end_time TIME NOT NULL, 
	quota INTEGER, 
	is_active BOOL NOT NULL DEFAULT true, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_slot_tenant_time UNIQUE (tenant_id, start_time, end_time), 
	CONSTRAINT ck_slot_time_order CHECK (end_time > start_time), 
	CONSTRAINT ck_slot_quota_positive CHECK (quota IS NULL OR quota > 0), 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_pickup_slots_tenant_id ON pickup_slots (tenant_id);

CREATE TABLE orders (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	order_number VARCHAR(30) NOT NULL, 
	student_id INTEGER NOT NULL, 
	tenant_id INTEGER NOT NULL, 
	slot_id INTEGER NOT NULL, 
	pickup_date DATE NOT NULL, 
	note VARCHAR(255), 
	total_price NUMERIC(12, 2) NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	payment_status VARCHAR(30) NOT NULL, 
	rejection_reason VARCHAR(255), 
	created_at DATETIME NOT NULL DEFAULT now(), 
	updated_at DATETIME NOT NULL DEFAULT now(), 
	PRIMARY KEY (id), 
	CONSTRAINT ck_orders_total_nonneg CHECK (total_price >= 0), 
	CONSTRAINT ck_orders_reject_reason CHECK (status <> 'ditolak' OR (rejection_reason IS NOT NULL AND rejection_reason <> '')), 
	UNIQUE (order_number), 
	FOREIGN KEY(student_id) REFERENCES users (id) ON DELETE RESTRICT, 
	FOREIGN KEY(tenant_id) REFERENCES tenants (id) ON DELETE RESTRICT, 
	FOREIGN KEY(slot_id) REFERENCES pickup_slots (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_orders_slot_date ON orders (slot_id, pickup_date);
CREATE INDEX ix_orders_student_created ON orders (student_id, created_at);
CREATE INDEX ix_orders_tenant_status ON orders (tenant_id, status);

CREATE TABLE notifications (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	user_id INTEGER NOT NULL, 
	order_id INTEGER, 
	type VARCHAR(30) NOT NULL, 
	message VARCHAR(255) NOT NULL, 
	is_read BOOL NOT NULL DEFAULT false, 
	created_at DATETIME NOT NULL DEFAULT now(), 
	read_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
	FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_notif_user_read_time ON notifications (user_id, is_read, created_at);
CREATE INDEX ix_notifications_order_id ON notifications (order_id);

CREATE TABLE order_items (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	order_id INTEGER NOT NULL, 
	menu_id INTEGER NOT NULL, 
	quantity INTEGER NOT NULL, 
	unit_price NUMERIC(12, 2) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_order_item_menu UNIQUE (order_id, menu_id), 
	CONSTRAINT ck_order_items_qty_positive CHECK (quantity > 0), 
	CONSTRAINT ck_order_items_price_nonneg CHECK (unit_price >= 0), 
	FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE, 
	FOREIGN KEY(menu_id) REFERENCES menus (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_order_items_menu_id ON order_items (menu_id);
CREATE INDEX ix_order_items_order_id ON order_items (order_id);

CREATE TABLE order_status_history (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	order_id INTEGER NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	changed_by_id INTEGER, 
	note VARCHAR(255), 
	changed_at DATETIME NOT NULL DEFAULT now(), 
	PRIMARY KEY (id), 
	FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE, 
	FOREIGN KEY(changed_by_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_history_order_time ON order_status_history (order_id, changed_at);

CREATE TABLE payments (
	id INTEGER NOT NULL AUTO_INCREMENT, 
	order_id INTEGER NOT NULL, 
	method VARCHAR(30) NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	amount NUMERIC(12, 2) NOT NULL, 
	provider VARCHAR(30), 
	provider_ref VARCHAR(100), 
	confirmed_by_id INTEGER, 
	paid_at DATETIME, 
	created_at DATETIME NOT NULL DEFAULT now(), 
	updated_at DATETIME NOT NULL DEFAULT now(), 
	PRIMARY KEY (id), 
	CONSTRAINT ck_payments_amount_nonneg CHECK (amount >= 0), 
	FOREIGN KEY(order_id) REFERENCES orders (id) ON DELETE CASCADE, 
	UNIQUE (provider_ref), 
	FOREIGN KEY(confirmed_by_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_payments_order_id ON payments (order_id);
