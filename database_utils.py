from datetime import datetime, timedelta

from sqlalchemy import select
from werkzeug.security import generate_password_hash

from extensions import db
from models import Category, Property, User


TEST_DESCRIPTION = "Текст для теста описания"
PREMIUM_EARLY_ACCESS_DAYS = 3


def _run_postgres_compat_migrations():
    statements = [
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS identifier VARCHAR(255)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS email VARCHAR(255)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS display_name VARCHAR(255)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS phone VARCHAR(50)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS otp_code VARCHAR(6)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS otp_sent_at TIMESTAMP",
        "ALTER TABLE users ALTER COLUMN username DROP NOT NULL",
        "ALTER TABLE users ALTER COLUMN password_hash DROP NOT NULL",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS is_blocked INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS premium_until TIMESTAMP",
        "ALTER TABLE properties ADD COLUMN IF NOT EXISTS floor INTEGER",
        "ALTER TABLE properties ADD COLUMN IF NOT EXISTS total_floors INTEGER",
        "ALTER TABLE properties ADD COLUMN IF NOT EXISTS building_year INTEGER",
        "ALTER TABLE properties ADD COLUMN IF NOT EXISTS building_type VARCHAR(120)",
        "ALTER TABLE properties ADD COLUMN IF NOT EXISTS renovation VARCHAR(120)",
        "ALTER TABLE properties ADD COLUMN IF NOT EXISTS balcony VARCHAR(120)",
        "ALTER TABLE properties ADD COLUMN IF NOT EXISTS premium_only INTEGER DEFAULT 0",
        "ALTER TABLE properties ADD COLUMN IF NOT EXISTS premium_available_at TIMESTAMP",
        "ALTER TABLE applications ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
        "ALTER TABLE applications ADD COLUMN IF NOT EXISTS admin_comment TEXT",
        "ALTER TABLE selection_requests ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
        "ALTER TABLE selection_requests ADD COLUMN IF NOT EXISTS admin_comment TEXT",
        "ALTER TABLE email_login_codes ADD COLUMN IF NOT EXISTS user_id INTEGER",
        "ALTER TABLE email_login_codes ADD COLUMN IF NOT EXISTS sent_at TIMESTAMP",
        """
        INSERT INTO users (identifier, email, username, password_hash, role, is_blocked)
        SELECT email, email, email, 'otp-login', 'user', 0
        FROM email_login_codes
        WHERE email IS NOT NULL
          AND NOT EXISTS (
              SELECT 1
              FROM users
              WHERE users.email = email_login_codes.email
          )
        """,
        """
        UPDATE email_login_codes
        SET user_id = users.id
        FROM users
        WHERE email_login_codes.email = users.email
          AND email_login_codes.user_id IS NULL
        """,
        "ALTER TABLE email_login_codes ALTER COLUMN user_id SET NOT NULL",
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conname = 'fk_email_login_codes_user_id'
            ) THEN
                ALTER TABLE email_login_codes
                ADD CONSTRAINT fk_email_login_codes_user_id
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;
            END IF;
        END $$;
        """,
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_email_login_codes_user_id ON email_login_codes (user_id)",
        "CREATE TABLE IF NOT EXISTS favorites (id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), property_id INTEGER NOT NULL REFERENCES properties(id), created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_favorites_user_property ON favorites (user_id, property_id)",
        "CREATE TABLE IF NOT EXISTS applications (id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), property_id INTEGER NOT NULL REFERENCES properties(id), application_type VARCHAR(80) NOT NULL, message TEXT, offer_price VARCHAR(80), status VARCHAR(40) DEFAULT 'Новая', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS selection_requests (id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), name VARCHAR(255) NOT NULL, phone VARCHAR(50) NOT NULL, status VARCHAR(40) DEFAULT 'Новая', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS property_images (id SERIAL PRIMARY KEY, property_id INTEGER NOT NULL REFERENCES properties(id) ON DELETE CASCADE, image_path VARCHAR(255) NOT NULL, sort_order INTEGER DEFAULT 0, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS user_preferences (id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL UNIQUE REFERENCES users(id), deal_type VARCHAR(80), category_id INTEGER REFERENCES categories(id), rooms INTEGER, price_from INTEGER, price_to INTEGER, location VARCHAR(255), min_area DOUBLE PRECISION, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS payment_orders (id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), service_name VARCHAR(255) NOT NULL, amount INTEGER NOT NULL, status VARCHAR(80) DEFAULT 'Оплачено', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS viewing_appointments (id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), property_id INTEGER NOT NULL REFERENCES properties(id), appointment_at TIMESTAMP NOT NULL, status VARCHAR(40) DEFAULT 'Новая', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, admin_comment TEXT)",
    ]

    for statement in statements:
        db.session.execute(db.text(statement))


def _run_sqlite_compat_migrations():
    statements = [
        "ALTER TABLE users ADD COLUMN is_blocked INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN premium_until TIMESTAMP",
        "ALTER TABLE properties ADD COLUMN floor INTEGER",
        "ALTER TABLE properties ADD COLUMN total_floors INTEGER",
        "ALTER TABLE properties ADD COLUMN building_year INTEGER",
        "ALTER TABLE properties ADD COLUMN building_type VARCHAR(120)",
        "ALTER TABLE properties ADD COLUMN renovation VARCHAR(120)",
        "ALTER TABLE properties ADD COLUMN balcony VARCHAR(120)",
        "ALTER TABLE properties ADD COLUMN premium_only INTEGER DEFAULT 0",
        "ALTER TABLE properties ADD COLUMN premium_available_at TIMESTAMP",
        "ALTER TABLE applications ADD COLUMN updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
        "ALTER TABLE applications ADD COLUMN admin_comment TEXT",
        "ALTER TABLE selection_requests ADD COLUMN updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
        "ALTER TABLE selection_requests ADD COLUMN admin_comment TEXT",
        "ALTER TABLE email_login_codes ADD COLUMN user_id INTEGER REFERENCES users(id)",
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_email_login_codes_user_id ON email_login_codes (user_id)",
        "CREATE TABLE IF NOT EXISTS user_preferences (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL UNIQUE REFERENCES users(id), deal_type VARCHAR(80), category_id INTEGER REFERENCES categories(id), rooms INTEGER, price_from INTEGER, price_to INTEGER, location VARCHAR(255), min_area FLOAT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS payment_orders (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), service_name VARCHAR(255) NOT NULL, amount INTEGER NOT NULL, status VARCHAR(80) DEFAULT 'Оплачено', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS viewing_appointments (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), property_id INTEGER NOT NULL REFERENCES properties(id), appointment_at TIMESTAMP NOT NULL, status VARCHAR(40) DEFAULT 'Новая', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, admin_comment TEXT)",
    ]

    for statement in statements:
        try:
            db.session.execute(db.text(statement))
        except Exception:
            db.session.rollback()


def seed_initial_data():
    if not Category.query.first():
        apartment = Category(name="Квартира", slug="apartment")
        house = Category(name="Дом", slug="house")
        studio = Category(name="Студия", slug="studio")
        db.session.add_all([apartment, house, studio])
        db.session.commit()

        properties = [
            Property(title="2-комнатная квартира, центр", deal_type="Продажа", price=6200000, area=58, rooms=2, location="Челябинск, ул. Труда", description=TEST_DESCRIPTION, image_class="image-one", category_id=apartment.id, floor=5, total_floors=16, building_year=2016, building_type="Монолитный", renovation="Современный ремонт", balcony="Лоджия"),
            Property(title="Коттедж с участком", deal_type="Продажа", price=11800000, area=140, rooms=4, location="Челябинская область, Кременкуль", description=TEST_DESCRIPTION, image_class="image-two", category_id=house.id, floor=1, total_floors=2, building_year=2020, building_type="Кирпичный", renovation="Чистовая отделка", balcony="Терраса"),
            Property(title="Светлая студия в новостройке", deal_type="Продажа", price=3900000, area=28, rooms=1, location="Челябинск, Парковый", description=TEST_DESCRIPTION, image_class="image-three", category_id=studio.id, floor=9, total_floors=18, building_year=2023, building_type="Монолитный", renovation="Предчистовая отделка", balcony="Балкон"),
            Property(title="3-комнатная квартира у парка", deal_type="Продажа", price=7900000, area=74, rooms=3, location="Челябинск, Северо-Запад", description=TEST_DESCRIPTION, image_class="image-four", category_id=apartment.id, floor=7, total_floors=10, building_year=2014, building_type="Панельный", renovation="Косметический ремонт", balcony="Лоджия"),
        ]
        db.session.add_all(properties)

    characteristic_sets = [
        (5, 16, 2016, "Монолитный", "Современный ремонт", "Лоджия"),
        (2, 9, 2012, "Кирпичный", "Косметический ремонт", "Балкон"),
        (9, 18, 2023, "Монолитный", "Предчистовая отделка", "Лоджия"),
        (1, 2, 2020, "Кирпичный", "Чистовая отделка", "Терраса"),
        (7, 10, 2014, "Панельный", "Евроремонт", "Балкон"),
        (12, 24, 2021, "Монолитно-кирпичный", "Дизайнерский ремонт", "Лоджия"),
        (3, 5, 2008, "Кирпичный", "Хорошее состояние", "Балкон"),
        (15, 17, 2019, "Панельный", "Современный ремонт", "Лоджия"),
    ]
    for index, property_item in enumerate(Property.query.order_by(Property.id).all()):
        floor, total_floors, building_year, building_type, renovation, balcony = characteristic_sets[index % len(characteristic_sets)]
        property_item.description = TEST_DESCRIPTION
        property_item.floor = property_item.floor or floor
        property_item.total_floors = property_item.total_floors or max(total_floors, property_item.floor or 1)
        property_item.building_year = property_item.building_year or building_year
        property_item.building_type = property_item.building_type or building_type
        property_item.renovation = property_item.renovation or renovation
        property_item.balcony = property_item.balcony or balcony
        if property_item.premium_only and not property_item.premium_available_at:
            property_item.premium_available_at = datetime.utcnow() + timedelta(days=PREMIUM_EARLY_ACCESS_DAYS)

    admin_user = db.session.execute(select(User).where(User.username == "admin")).scalar_one_or_none()
    if not admin_user:
        db.session.add(User(
            username="admin",
            email="admin@gmail.com",
            identifier="admin@gmail.com",
            display_name="Администратор",
            password_hash=generate_password_hash("admin"),
            role="admin",
            is_blocked=0,
        ))
    else:
        admin_user.email = "admin@gmail.com"
        admin_user.identifier = "admin@gmail.com"
        admin_user.display_name = admin_user.display_name or "Администратор"
        admin_user.password_hash = generate_password_hash("admin")
        admin_user.role = "admin"
        admin_user.is_blocked = 0

    db.session.commit()


def initialize_database(app):
    with app.app_context():
        db.create_all()

        if db.engine.dialect.name == "postgresql":
            try:
                _run_postgres_compat_migrations()
                db.session.commit()
            except Exception as error:
                db.session.rollback()
                print(f"Миграция не потребовалась или ошибка: {error}")
        elif db.engine.dialect.name == "sqlite":
            _run_sqlite_compat_migrations()
            db.session.commit()

        seed_initial_data()
