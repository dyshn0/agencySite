from datetime import datetime

from sqlalchemy.orm import Mapped, mapped_column

from extensions import db


class Category(db.Model):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(unique=True, nullable=False)

    properties = db.relationship("Property", backref="category")


class Property(db.Model):
    __tablename__ = "properties"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(nullable=False)
    deal_type: Mapped[str] = mapped_column(nullable=False)
    price: Mapped[int] = mapped_column(nullable=False)
    area: Mapped[float] = mapped_column(nullable=False)
    rooms: Mapped[int] = mapped_column(nullable=True)
    location: Mapped[str] = mapped_column(nullable=False)
    description: Mapped[str] = mapped_column(nullable=False)
    image_class: Mapped[str] = mapped_column(nullable=False)
    is_published: Mapped[int] = mapped_column(default=1)
    premium_only: Mapped[int] = mapped_column(default=0)
    premium_available_at: Mapped[datetime] = mapped_column(nullable=True)
    category_id: Mapped[int] = mapped_column(db.ForeignKey("categories.id"))
    floor: Mapped[int] = mapped_column(nullable=True)
    total_floors: Mapped[int] = mapped_column(nullable=True)
    building_year: Mapped[int] = mapped_column(nullable=True)
    building_type: Mapped[str] = mapped_column(nullable=True)
    renovation: Mapped[str] = mapped_column(nullable=True)
    balcony: Mapped[str] = mapped_column(nullable=True)

    images = db.relationship(
        "PropertyImage",
        backref="property",
        cascade="all, delete-orphan",
        order_by="PropertyImage.sort_order",
    )


class PropertyImage(db.Model):
    __tablename__ = "property_images"

    id: Mapped[int] = mapped_column(primary_key=True)
    property_id: Mapped[int] = mapped_column(db.ForeignKey("properties.id"), nullable=False)
    image_path: Mapped[str] = mapped_column(nullable=False)
    sort_order: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)


class UserPreference(db.Model):
    __tablename__ = "user_preferences"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(db.ForeignKey("users.id"), nullable=False, unique=True)
    deal_type: Mapped[str] = mapped_column(nullable=True)
    category_id: Mapped[int] = mapped_column(db.ForeignKey("categories.id"), nullable=True)
    rooms: Mapped[int] = mapped_column(nullable=True)
    price_from: Mapped[int] = mapped_column(nullable=True)
    price_to: Mapped[int] = mapped_column(nullable=True)
    location: Mapped[str] = mapped_column(nullable=True)
    min_area: Mapped[float] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)

    user = db.relationship("User")
    category = db.relationship("Category")


class User(db.Model):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    identifier: Mapped[str] = mapped_column(unique=True, nullable=True)
    email: Mapped[str] = mapped_column(unique=True, nullable=True)
    display_name: Mapped[str] = mapped_column(nullable=True)
    phone: Mapped[str] = mapped_column(nullable=True)
    otp_code: Mapped[str] = mapped_column(nullable=True)
    otp_sent_at: Mapped[datetime] = mapped_column(nullable=True)
    username: Mapped[str] = mapped_column(unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(nullable=True)
    role: Mapped[str] = mapped_column(default="user")
    is_blocked: Mapped[int] = mapped_column(default=0)
    premium_until: Mapped[datetime] = mapped_column(nullable=True)


class PaymentOrder(db.Model):
    __tablename__ = "payment_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(db.ForeignKey("users.id"), nullable=False)
    service_name: Mapped[str] = mapped_column(nullable=False)
    amount: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(default="Оплачено")
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    user = db.relationship("User")


class EmailLoginCode(db.Model):
    __tablename__ = "email_login_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(db.ForeignKey("users.id"), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(unique=True, nullable=False)
    code: Mapped[str] = mapped_column(nullable=False)
    expires_at: Mapped[datetime] = mapped_column(nullable=False)
    sent_at: Mapped[datetime] = mapped_column(nullable=True)

    user = db.relationship("User")


class Favorite(db.Model):
    __tablename__ = "favorites"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(db.ForeignKey("users.id"), nullable=False)
    property_id: Mapped[int] = mapped_column(db.ForeignKey("properties.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

    property = db.relationship("Property")


class UserApplication(db.Model):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(db.ForeignKey("users.id"), nullable=False)
    property_id: Mapped[int] = mapped_column(db.ForeignKey("properties.id"), nullable=False)
    application_type: Mapped[str] = mapped_column(nullable=False)
    message: Mapped[str] = mapped_column(nullable=True)
    offer_price: Mapped[str] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(default="Новая")
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)
    admin_comment: Mapped[str] = mapped_column(nullable=True)

    property = db.relationship("Property")
    user = db.relationship("User")


class SelectionRequest(db.Model):
    __tablename__ = "selection_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(db.ForeignKey("users.id"), nullable=False)
    name: Mapped[str] = mapped_column(nullable=False)
    phone: Mapped[str] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(default="Новая")
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)
    admin_comment: Mapped[str] = mapped_column(nullable=True)

    user = db.relationship("User")


class ViewingAppointment(db.Model):
    __tablename__ = "viewing_appointments"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(db.ForeignKey("users.id"), nullable=False)
    property_id: Mapped[int] = mapped_column(db.ForeignKey("properties.id"), nullable=False)
    appointment_at: Mapped[datetime] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(default="Новая")
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow, onupdate=datetime.utcnow)
    admin_comment: Mapped[str] = mapped_column(nullable=True)

    user = db.relationship("User")
    property = db.relationship("Property")
