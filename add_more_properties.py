from app import app, db, Property, Category
import random

with app.app_context():
    categories = Category.query.all()
    if not categories:
        print("Категории не найдены!")
        exit()

    new_properties = []
    for i in range(1, 11):
        cat = random.choice(categories)
        p = Property(
            title=f"Тестовый объект #{i}",
            deal_type="Продажа" if i % 2 == 0 else "Аренда",
            price=random.randint(1000000, 15000000),
            area=random.randint(20, 150),
            rooms=random.randint(1, 5),
            location=f"Челябинск, район {i}",
            description=f"Это тестовый объект номер {i} для заполнения каталога.",
            image_class=f"image-{random.choice(['one', 'two', 'three', 'four'])}",
            category_id=cat.id
        )
        new_properties.append(p)
    
    db.session.add_all(new_properties)
    db.session.commit()
    print(f"Добавлено {len(new_properties)} объектов!")
