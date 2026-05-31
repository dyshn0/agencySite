from app import app, db, Property

with app.app_context():
    count = Property.query.count()
    print(f"Total properties in DB: {count}")
    for p in Property.query.all():
        print(f"Property: {p.title}, Category ID: {p.category_id}")
