from app import app, db, Property, Category
from sqlalchemy import select

with app.app_context():
    query = select(Property).join(Category)
    properties = db.session.execute(query.order_by(Property.price)).scalars().all()
    print(f"Properties found: {len(properties)}")
    for p in properties:
        print(f"Property: {p.title}")
