CREATE TABLE categories (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL UNIQUE,
    slug VARCHAR(255) NOT NULL UNIQUE
);

CREATE TABLE properties (
    id SERIAL PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    deal_type VARCHAR(80) NOT NULL,
    price INTEGER NOT NULL,
    area FLOAT NOT NULL,
    rooms INTEGER,
    location VARCHAR(255) NOT NULL,
    description TEXT NOT NULL,
    image_class VARCHAR(80) NOT NULL,
    is_published INTEGER NOT NULL DEFAULT 1,
    premium_only INTEGER NOT NULL DEFAULT 0,
    premium_available_at TIMESTAMP,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    floor INTEGER,
    total_floors INTEGER,
    building_year INTEGER,
    building_type VARCHAR(120),
    renovation VARCHAR(120),
    balcony VARCHAR(120)
);

CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    identifier VARCHAR(255) UNIQUE,
    email VARCHAR(255) UNIQUE,
    display_name VARCHAR(255),
    phone VARCHAR(50),
    otp_code VARCHAR(6),
    otp_sent_at TIMESTAMP,
    username VARCHAR(255) UNIQUE,
    password_hash VARCHAR(255),
    role VARCHAR(40) NOT NULL DEFAULT 'user',
    is_blocked INTEGER NOT NULL DEFAULT 0,
    premium_until TIMESTAMP
);

CREATE TABLE email_login_codes (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    email VARCHAR(255) NOT NULL UNIQUE,
    code VARCHAR(20) NOT NULL,
    expires_at TIMESTAMP NOT NULL,
    sent_at TIMESTAMP
);

CREATE TABLE property_images (
    id SERIAL PRIMARY KEY,
    property_id INTEGER NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    image_path VARCHAR(255) NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    admin_comment TEXT
);

CREATE TABLE user_preferences (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id),
    deal_type VARCHAR(80),
    category_id INTEGER REFERENCES categories(id),
    rooms INTEGER,
    price_from INTEGER,
    price_to INTEGER,
    location VARCHAR(255),
    min_area DOUBLE PRECISION,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE payment_orders (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    service_name VARCHAR(255) NOT NULL,
    amount INTEGER NOT NULL,
    status VARCHAR(80) DEFAULT 'Оплачено',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE viewing_appointments (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    property_id INTEGER NOT NULL REFERENCES properties(id),
    appointment_at TIMESTAMP NOT NULL,
    status VARCHAR(40) DEFAULT 'Новая',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    admin_comment TEXT
);

CREATE TABLE favorites (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    property_id INTEGER NOT NULL REFERENCES properties(id),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    admin_comment TEXT
);

CREATE UNIQUE INDEX ix_favorites_user_property ON favorites (user_id, property_id);

CREATE TABLE applications (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    property_id INTEGER NOT NULL REFERENCES properties(id),
    application_type VARCHAR(80) NOT NULL,
    message TEXT,
    offer_price VARCHAR(80),
    status VARCHAR(40) DEFAULT 'Новая',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE selection_requests (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    name VARCHAR(255) NOT NULL,
    phone VARCHAR(50) NOT NULL,
    status VARCHAR(40) DEFAULT 'Новая',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
