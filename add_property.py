from app import app, db, Property

with app.app_context():
    # Добавляем тестовую квартиру
    # category_id=1 - это Квартира (по логике в initialize_database)
    p = Property(
        title="Тестовая квартира для проверки",
        deal_type="Продажа",
        price=10000000,
        area=50.0,
        rooms=2,
        location="Челябинск, центр",
        description="Это квартира, добавленная через скрипт для проверки базы данных.",
        image_class="image-one",
        category_id=1
    )
    db.session.add(p)
    db.session.commit()
    print("Тестовая квартира успешно добавлена в PostgreSQL!")
