import os
import secrets
import smtplib
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

from flask import Flask, current_app, flash, has_app_context, jsonify, redirect, render_template, request, session, url_for
from sqlalchemy import func, select
from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from database_utils import initialize_database as initialize_database_for_app
from extensions import db
from models import Category, EmailLoginCode, Favorite, PaymentOrder, Property, PropertyImage, SelectionRequest, User, UserApplication, UserPreference, ViewingAppointment
from services import SERVICES


AUTH_CODE_COOLDOWN_SECONDS = 60
MAX_DISPLAY_NAME_LENGTH = 32
APPLICATION_STATUSES = ["Новая", "В работе", "Отменена", "Закрыта"]
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ADMIN_PROPERTIES_PER_PAGE = 8
NON_DELIVERABLE_EMAIL_DOMAINS = {"example.com", "example.org", "example.net", "test.local"}
MATCH_WEIGHTS = {
    "price": 30,
    "location": 20,
    "category": 18,
    "deal_type": 10,
    "rooms": 12,
    "area": 10,
}
MIN_RECOMMENDATION_PROFILE_WEIGHT = 50
PREMIUM_SERVICE_NAME = "DomCore Priority"
PREMIUM_PRICE = 990
PREMIUM_DAYS = 30
PREMIUM_EARLY_ACCESS_DAYS = 3


def is_valid_display_name(name):
    return 1 <= len(name) <= MAX_DISPLAY_NAME_LENGTH


def find_user_for_password_login(login):
    login = (login or "").strip().lower()
    if not login:
        return None

    return db.session.execute(
        select(User).where(
            (User.username == login) |
            (User.email == login) |
            (User.identifier == login)
        )
    ).scalar_one_or_none()


def is_valid_password_hash(password_hash):
    return bool(password_hash) and password_hash != "otp-login"


def password_matches(user, password):
    if not user or not is_valid_password_hash(user.password_hash):
        return False

    try:
        return check_password_hash(user.password_hash, password)
    except ValueError:
        return False


def validate_new_password(password):
    checks = [
        len(password) >= 8,
        any(char.islower() for char in password),
        any(char.isupper() for char in password),
        any(char.isdigit() for char in password),
    ]
    if sum(checks) < 3:
        return "Пароль должен быть надежнее: минимум 8 символов, буквы разного регистра и цифра."
    return None


def get_email_code_subject(purpose):
    if purpose in {"password_reset", "account_password_change"}:
        return "Код для смены пароля в аккаунте DomCore"
    return "Код входа DomCore"


def is_email_identifier(identifier):
    return "@" in identifier and "." in identifier.rsplit("@", 1)[-1]


def get_retry_after(sent_at):
    if not sent_at:
        return 0

    elapsed = (datetime.utcnow() - sent_at).total_seconds()
    return max(0, int(AUTH_CODE_COOLDOWN_SECONDS - elapsed))


def send_email_code(email, code, subject="Код входа DomCore"):
    email_domain = (email or "").rsplit("@", 1)[-1].lower()
    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_username = os.getenv("SMTP_USERNAME")
    smtp_password = os.getenv("SMTP_PASSWORD")
    smtp_from = os.getenv("SMTP_FROM", smtp_username or "noreply@domcore.local")

    if (
        (has_app_context() and current_app.config.get("TESTING"))
        or email_domain in NON_DELIVERABLE_EMAIL_DOMAINS
        or not smtp_host
        or not smtp_username
        or not smtp_password
    ):
        print(f"DEBUG: Код для {email}: {code}")
        return True

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = smtp_from
    message["To"] = email
    message.set_content(f"Ваш код: {code}\n\nКод действует 10 минут.")

    with smtplib.SMTP(smtp_host, smtp_port) as server:
        server.starttls()
        server.login(smtp_username, smtp_password)
        server.send_message(message)

    return True


def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return db.session.get(User, user_id)


def is_premium_user(user):
    return bool(user and user.premium_until and user.premium_until > datetime.utcnow())


def can_view_premium_properties(user):
    return bool(user and (user.role == "admin" or is_premium_user(user)))


def is_property_premium_locked(property_item, user):
    if not property_item or not property_item.premium_only:
        return False
    if can_view_premium_properties(user):
        return False
    if property_item.premium_available_at and property_item.premium_available_at <= datetime.utcnow():
        return False
    return True


def is_property_in_early_access(property_item):
    return bool(
        property_item
        and property_item.premium_only
        and property_item.premium_available_at
        and property_item.premium_available_at > datetime.utcnow()
    )


def get_user_display_name(user):
    if not user:
        return ""
    return user.display_name or user.email or user.identifier or user.username or f"Пользователь #{user.id}"


def get_digits(value):
    return "".join(char for char in (value or "") if char.isdigit())


def get_favorite_property_ids(user):
    if not user:
        return set()

    return set(
        db.session.execute(
            select(Favorite.property_id).where(Favorite.user_id == user.id)
        ).scalars().all()
    )


def get_property_cover(property_item):
    if property_item and property_item.images:
        return property_item.images[0].image_path
    return None


def allowed_image_file(filename):
    return Path(filename or "").suffix.lower() in ALLOWED_IMAGE_EXTENSIONS


def save_property_images(property_item, files):
    images = [file for file in files if file and file.filename]
    if not images:
        return []

    upload_dir = Path(current_app.root_path) / "static" / "uploads" / "properties"
    upload_dir.mkdir(parents=True, exist_ok=True)
    next_order = max((image.sort_order for image in property_item.images), default=-1) + 1
    saved_images = []

    for index, file in enumerate(images):
        if not allowed_image_file(file.filename):
            flash(f"Файл {file.filename} пропущен: поддерживаются JPG, PNG и WEBP.", "error")
            continue

        safe_name = secure_filename(file.filename)
        filename = f"property-{property_item.id}-{int(datetime.utcnow().timestamp())}-{index}-{safe_name}"
        relative_path = f"uploads/properties/{filename}"
        file.save(upload_dir / filename)
        saved_images.append(PropertyImage(
            property_id=property_item.id,
            image_path=relative_path,
            sort_order=next_order + index,
        ))

    db.session.add_all(saved_images)
    return saved_images


def delete_property_image_file(image):
    image_path = Path(current_app.root_path) / "static" / image.image_path
    if image_path.exists():
        image_path.unlink()


def get_admin_property_pagination():
    page = request.args.get("property_page", 1, type=int)
    search = request.args.get("property_q", "").strip()
    status = request.args.get("property_status", "all")
    query = select(Property).order_by(Property.id.desc())

    if search:
        query = query.where(
            Property.title.ilike(f"%{search}%") |
            Property.location.ilike(f"%{search}%")
        )
    if status == "published":
        query = query.where(Property.is_published == 1)
    elif status == "draft":
        query = query.where(Property.is_published == 0)

    return db.paginate(query, page=page, per_page=ADMIN_PROPERTIES_PER_PAGE, error_out=False), {
        "q": search,
        "status": status,
    }


def get_user_preference(user):
    if not user:
        return None

    return db.session.execute(
        select(UserPreference).where(UserPreference.user_id == user.id)
    ).scalar_one_or_none()


def calculate_property_match(property_item, preference):
    result = get_property_match_result(property_item, preference)
    return result["score"] if result else None


def get_preference_match_weight(preference):
    if not preference:
        return 0

    weight = 0
    if preference.price_from or preference.price_to:
        weight += MATCH_WEIGHTS["price"]
    if preference.location:
        weight += MATCH_WEIGHTS["location"]
    if preference.category_id:
        weight += MATCH_WEIGHTS["category"]
    if preference.deal_type:
        weight += MATCH_WEIGHTS["deal_type"]
    if preference.rooms:
        weight += MATCH_WEIGHTS["rooms"]
    if preference.min_area:
        weight += MATCH_WEIGHTS["area"]
    return weight


def get_property_match_result(property_item, preference):
    if not property_item or not preference:
        return None
    if get_preference_match_weight(preference) < MIN_RECOMMENDATION_PROFILE_WEIGHT:
        return None

    score = 0
    total = 0
    reasons = []

    def add_score(weight_key, points, reason=None):
        nonlocal score, total
        weight = MATCH_WEIGHTS[weight_key]
        total += weight
        score += min(points, weight)
        if reason and points > 0:
            reasons.append(reason)

    if preference.deal_type:
        if property_item.deal_type == preference.deal_type:
            add_score("deal_type", MATCH_WEIGHTS["deal_type"], f"тип сделки совпадает: {property_item.deal_type.lower()}")
        else:
            add_score("deal_type", 0)

    if preference.category_id:
        if property_item.category_id == preference.category_id:
            add_score("category", MATCH_WEIGHTS["category"], f"подходит тип объекта: {property_item.category.name.lower()}")
        else:
            add_score("category", 0)

    if preference.rooms:
        if property_item.rooms == preference.rooms:
            add_score("rooms", MATCH_WEIGHTS["rooms"], f"точно подходит количество комнат: {property_item.rooms}")
        elif property_item.rooms and abs(property_item.rooms - preference.rooms) == 1:
            add_score("rooms", 8, f"количество комнат близко к желаемому: {property_item.rooms}")
        elif property_item.rooms and abs(property_item.rooms - preference.rooms) == 2:
            add_score("rooms", 4)
        else:
            add_score("rooms", 0)

    if preference.price_from or preference.price_to:
        price_from = preference.price_from
        price_to = preference.price_to
        price_score = 0
        price_reason = None

        if price_from and price_to:
            if price_from <= property_item.price <= price_to:
                price_score = MATCH_WEIGHTS["price"]
                price_reason = "стоимость входит в указанный бюджет"
            elif property_item.price > price_to:
                over_budget = property_item.price - price_to
                if over_budget <= price_to * 0.1:
                    price_score = 18
                    price_reason = "цена немного выше бюджета, но остается близкой"
                elif over_budget <= price_to * 0.2:
                    price_score = 9
            else:
                under_budget = price_from - property_item.price
                if under_budget <= price_from * 0.15:
                    price_score = 16
                    price_reason = "цена немного ниже ожидаемого диапазона"
        elif price_to:
            if property_item.price <= price_to:
                price_score = MATCH_WEIGHTS["price"]
                price_reason = "стоимость не превышает бюджет"
            else:
                over_budget = property_item.price - price_to
                if over_budget <= price_to * 0.1:
                    price_score = 18
                    price_reason = "цена немного выше бюджета, но остается близкой"
                elif over_budget <= price_to * 0.2:
                    price_score = 9
        elif price_from:
            if property_item.price >= price_from:
                price_score = MATCH_WEIGHTS["price"]
                price_reason = "стоимость соответствует нижней границе бюджета"
            else:
                under_budget = price_from - property_item.price
                if under_budget <= price_from * 0.15:
                    price_score = 16
                    price_reason = "цена немного ниже ожидаемого диапазона"

        add_score("price", price_score, price_reason)

    if preference.location:
        requested_location = preference.location.lower().strip()
        property_location = property_item.location.lower()
        location_score = 0
        location_reason = None

        if requested_location in property_location:
            location_score = MATCH_WEIGHTS["location"]
            location_reason = f"локация совпадает с запросом: {preference.location}"
        else:
            requested_tokens = {
                token
                for token in requested_location.replace(",", " ").replace(".", " ").split()
                if len(token) >= 3
            }
            property_tokens = set(property_location.replace(",", " ").replace(".", " ").split())
            if requested_tokens:
                overlap = requested_tokens & property_tokens
                location_score = round(MATCH_WEIGHTS["location"] * len(overlap) / len(requested_tokens))
                if location_score >= 8:
                    location_reason = "локация частично совпадает с запросом"

        add_score("location", location_score, location_reason)

    if preference.min_area:
        if property_item.area >= preference.min_area:
            add_score("area", MATCH_WEIGHTS["area"], f"площадь не меньше желаемой: {property_item.area:g} м2")
        elif property_item.area >= preference.min_area * 0.9:
            add_score("area", 5, "площадь немного меньше желаемой")
        else:
            add_score("area", 0)

    if total == 0:
        return None

    return {
        "score": round(score / total * 100),
        "reasons": reasons[:5],
    }


def get_recommendations_for_user(user, limit=6):
    preference = get_user_preference(user)
    if not preference:
        return []
    if get_preference_match_weight(preference) < MIN_RECOMMENDATION_PROFILE_WEIGHT:
        return []

    query = select(Property).where(Property.is_published == 1)
    properties = db.session.execute(query).scalars().all()
    properties = [property_item for property_item in properties if not is_property_premium_locked(property_item, user)]
    ranked = []
    for property_item in properties:
        match = get_property_match_result(property_item, preference)
        ranked.append((property_item, match["score"] if match else 0, match["reasons"] if match else []))

    return sorted(ranked, key=lambda item: (item[1], item[0].id), reverse=True)[:limit]


def build_demand_analytics():
    properties = db.session.execute(select(Property).order_by(Property.id.desc())).scalars().all()
    favorites_count = dict(
        db.session.execute(
            select(Favorite.property_id, func.count(Favorite.id)).group_by(Favorite.property_id)
        ).all()
    )
    applications_count = dict(
        db.session.execute(
            select(UserApplication.property_id, func.count(UserApplication.id)).group_by(UserApplication.property_id)
        ).all()
    )

    property_rows = []
    for property_item in properties:
        favorites = favorites_count.get(property_item.id, 0)
        applications = applications_count.get(property_item.id, 0)
        demand_score = favorites * 2 + applications * 3
        if demand_score:
            property_rows.append({
                "property": property_item,
                "favorites": favorites,
                "applications": applications,
                "score": demand_score,
            })

    popular_locations = db.session.execute(
        select(Property.location, func.count(UserApplication.id))
        .join(UserApplication, UserApplication.property_id == Property.id)
        .group_by(Property.location)
        .order_by(func.count(UserApplication.id).desc())
        .limit(5)
    ).all()
    popular_categories = db.session.execute(
        select(Category.name, func.count(UserApplication.id))
        .join(Property, Property.category_id == Category.id)
        .join(UserApplication, UserApplication.property_id == Property.id)
        .group_by(Category.name)
        .order_by(func.count(UserApplication.id).desc())
        .limit(5)
    ).all()

    return {
        "top_properties": sorted(property_rows, key=lambda row: row["score"], reverse=True)[:5],
        "popular_locations": popular_locations,
        "popular_categories": popular_categories,
        "total_favorites": sum(favorites_count.values()),
        "total_object_applications": sum(applications_count.values()),
    }


def build_location_suggestions():
    locations = db.session.execute(select(Property.location).order_by(Property.location)).scalars().all()
    suggestions = set()
    for location in locations:
        parts = [part.strip() for part in (location or "").split(",") if part.strip()]
        for index in range(len(parts)):
            suggestions.add(", ".join(parts[:index + 1]))
    return sorted(suggestions)


def get_admin_users():
    user_id_query = request.args.get("user_id", "").strip()
    query = select(User).order_by(User.role.desc(), User.id.desc())

    if user_id_query.isdigit():
        query = query.where(User.id == int(user_id_query))

    return db.session.execute(query).scalars().all(), user_id_query


def get_admin_application_lists():
    raw_number_query = request.args.get("application_number", "").strip()
    number_query = raw_number_query.lstrip("#").upper()
    applications_query = select(UserApplication).order_by(UserApplication.created_at.desc())
    selection_query = select(SelectionRequest).order_by(SelectionRequest.created_at.desc())
    appointments_query = select(ViewingAppointment).order_by(ViewingAppointment.appointment_at.desc())

    if number_query:
        prefix = number_query[0] if number_query[0].isalpha() else ""
        digits = "".join(char for char in number_query if char.isdigit())
        if digits:
            request_id = int(digits)
            if prefix == "S":
                applications_query = applications_query.where(UserApplication.id == -1)
                selection_query = selection_query.where(SelectionRequest.id == request_id)
                appointments_query = appointments_query.where(ViewingAppointment.id == -1)
            elif prefix == "A":
                applications_query = applications_query.where(UserApplication.id == request_id)
                selection_query = selection_query.where(SelectionRequest.id == -1)
                appointments_query = appointments_query.where(ViewingAppointment.id == -1)
            elif prefix == "V":
                applications_query = applications_query.where(UserApplication.id == -1)
                selection_query = selection_query.where(SelectionRequest.id == -1)
                appointments_query = appointments_query.where(ViewingAppointment.id == request_id)
            else:
                applications_query = applications_query.where(UserApplication.id == request_id)
                selection_query = selection_query.where(SelectionRequest.id == request_id)
                appointments_query = appointments_query.where(ViewingAppointment.id == request_id)

    return (
        db.session.execute(applications_query).scalars().all(),
        db.session.execute(selection_query).scalars().all(),
        db.session.execute(appointments_query).scalars().all(),
        f"#{number_query}" if number_query else "",
    )


def require_admin():
    current_user = get_current_user()
    if not current_user or current_user.role != "admin" or current_user.is_blocked:
        flash("Для этого раздела нужны права администратора.", "error")
        return None
    return current_user


def normalize_numeric_filter(value):
    if not value:
        return None

    digits_only = "".join(char for char in value if char.isdigit())
    return digits_only or None


def parse_property_form(form):
    title = form.get("title", "").strip()
    deal_type = form.get("deal_type", "Продажа").strip()
    location = form.get("location", "").strip()
    description = form.get("description", "").strip()
    image_class = form.get("image_class", "image-one").strip() or "image-one"
    price = get_digits(form.get("price", ""))
    rooms = get_digits(form.get("rooms", ""))
    floor = get_digits(form.get("floor", ""))
    total_floors = get_digits(form.get("total_floors", ""))
    building_year = get_digits(form.get("building_year", ""))
    area_raw = form.get("area", "").replace(",", ".").strip()
    category_id = form.get("category_id", type=int)

    errors = []
    if not title:
        errors.append("Укажите название объекта.")
    if not price:
        errors.append("Укажите цену объекта.")
    if not area_raw:
        errors.append("Укажите площадь объекта.")
    if not location:
        errors.append("Укажите локацию объекта.")
    if not description:
        errors.append("Добавьте описание объекта.")
    if not category_id or not db.session.get(Category, category_id):
        errors.append("Выберите категорию объекта.")

    try:
        area = float(area_raw)
    except ValueError:
        area = 0
        errors.append("Площадь должна быть числом.")

    if area <= 0:
        errors.append("Площадь должна быть больше нуля.")

    return {
        "title": title,
        "deal_type": deal_type,
        "price": int(price) if price else 0,
        "area": area,
        "rooms": int(rooms) if rooms else None,
        "floor": int(floor) if floor else None,
        "total_floors": int(total_floors) if total_floors else None,
        "building_year": int(building_year) if building_year else None,
        "building_type": form.get("building_type", "").strip() or None,
        "renovation": form.get("renovation", "").strip() or None,
        "balcony": form.get("balcony", "").strip() or None,
        "location": location,
        "description": description,
        "image_class": image_class,
        "is_published": 1 if form.get("is_published") else 0,
        "premium_only": 1 if form.get("premium_only") else 0,
        "category_id": category_id,
    }, errors


def apply_property_form(property_item, data):
    was_premium_only = bool(property_item.premium_only)
    property_item.title = data["title"]
    property_item.deal_type = data["deal_type"]
    property_item.price = data["price"]
    property_item.area = data["area"]
    property_item.rooms = data["rooms"]
    property_item.floor = data["floor"]
    property_item.total_floors = data["total_floors"]
    property_item.building_year = data["building_year"]
    property_item.building_type = data["building_type"]
    property_item.renovation = data["renovation"]
    property_item.balcony = data["balcony"]
    property_item.location = data["location"]
    property_item.description = data["description"]
    property_item.image_class = data["image_class"]
    property_item.is_published = data["is_published"]
    property_item.premium_only = data["premium_only"]
    if property_item.premium_only and (not was_premium_only or not property_item.premium_available_at):
        property_item.premium_available_at = datetime.utcnow() + timedelta(days=PREMIUM_EARLY_ACCESS_DAYS)
    if not property_item.premium_only:
        property_item.premium_available_at = None
    property_item.category_id = data["category_id"]


def create_app(config_object=Config):
    app = Flask(__name__)
    app.config.from_object(config_object)
    db.init_app(app)

    @app.context_processor
    def inject_current_user():
        current_user = get_current_user()
        return {
            "current_user": current_user,
            "current_user_name": get_user_display_name(current_user),
            "property_cover": get_property_cover,
            "is_premium_account": is_premium_user,
            "can_view_premium_properties": can_view_premium_properties(current_user),
            "is_property_premium_locked": lambda property_item: is_property_premium_locked(property_item, current_user),
            "is_property_in_early_access": is_property_in_early_access,
            "property_match": lambda property_item: calculate_property_match(property_item, get_user_preference(current_user)),
            "property_match_reasons": lambda property_item: (get_property_match_result(property_item, get_user_preference(current_user)) or {}).get("reasons", []),
        }

    @app.route("/api/send-code", methods=["POST"])
    def send_code():
        data = request.get_json(silent=True) or {}
        identifier = data.get("identifier", "").strip().lower()
        purpose = data.get("purpose", "").strip()

        if not identifier:
            return jsonify({"success": False, "message": "Не указан телефон или email"})

        code = str(secrets.randbelow(9000) + 1000)
        now = datetime.utcnow()

        if is_email_identifier(identifier):
            user = db.session.execute(select(User).where(User.email == identifier)).scalar_one_or_none()
            if purpose == "password_reset" and not user:
                return jsonify({"success": False, "message": "Пользователь с таким email не найден"}), 404
            if user and user.is_blocked:
                return jsonify({"success": False, "message": "Аккаунт заблокирован администратором"}), 403
            if not user:
                user = User(
                    identifier=identifier,
                    email=identifier,
                    username=identifier,
                    password_hash="otp-login",
                    role="user",
                )
                db.session.add(user)
                db.session.flush()

            email_code = db.session.execute(
                select(EmailLoginCode).where(EmailLoginCode.user_id == user.id)
            ).scalar_one_or_none()

            if not email_code:
                email_code = EmailLoginCode(user_id=user.id, email=identifier, code=code, expires_at=now)
                db.session.add(email_code)

            retry_after = get_retry_after(email_code.sent_at)
            if retry_after > 0:
                return jsonify({
                    "success": False,
                    "message": f"Повторно запросить код можно через {retry_after} сек.",
                    "retry_after": retry_after,
                }), 429

            email_code.code = code
            email_code.email = identifier
            email_code.expires_at = now + timedelta(minutes=10)
            email_code.sent_at = now
            db.session.commit()

            try:
                send_email_code(identifier, code, get_email_code_subject(purpose))
            except Exception as error:
                db.session.rollback()
                print(f"Ошибка отправки email-кода: {error}")
                return jsonify({"success": False, "message": "Не удалось отправить код на email"}), 500

            return jsonify({"success": True, "message": "Код отправлен на email"})

        user = db.session.execute(select(User).where(User.identifier == identifier)).scalar_one_or_none()
        if user and user.is_blocked:
            return jsonify({"success": False, "message": "Аккаунт заблокирован администратором"}), 403
        if not user:
            user = User(identifier=identifier, role="user")
            db.session.add(user)

        retry_after = get_retry_after(user.otp_sent_at)
        if retry_after > 0:
            return jsonify({
                "success": False,
                "message": f"Повторно запросить код можно через {retry_after} сек.",
                "retry_after": retry_after,
            }), 429

        user.otp_code = code
        user.otp_sent_at = now
        db.session.commit()

        print(f"DEBUG: Код для {identifier}: {code}")
        return jsonify({"success": True, "message": "Код отправлен"})

    @app.route("/api/verify-code", methods=["POST"])
    def verify_code():
        data = request.get_json(silent=True) or {}
        identifier = data.get("identifier", "").strip().lower()
        code = data.get("code", "").strip()
        purpose = data.get("purpose", "").strip()

        if is_email_identifier(identifier):
            user = db.session.execute(select(User).where(User.email == identifier)).scalar_one_or_none()
            if not user:
                return jsonify({"success": False, "message": "Неверный код"})
            if user.is_blocked:
                return jsonify({"success": False, "message": "Аккаунт заблокирован администратором"})

            email_code = db.session.execute(
                select(EmailLoginCode).where(EmailLoginCode.user_id == user.id)
            ).scalar_one_or_none()

            if not email_code or email_code.code != code:
                return jsonify({"success": False, "message": "Неверный код"})

            if email_code.expires_at < datetime.utcnow():
                db.session.delete(email_code)
                db.session.commit()
                return jsonify({"success": False, "message": "Срок действия кода истек"})

            user.identifier = identifier
            user.email = identifier
            db.session.delete(email_code)
            db.session.commit()
            session["user_id"] = user.id
            if purpose in {"password_reset", "account_password_change"}:
                session["password_reset_verified_email"] = identifier
            return jsonify({"success": True})

        user = db.session.execute(select(User).where(User.identifier == identifier)).scalar_one_or_none()
        if user and user.otp_code == code:
            if user.is_blocked:
                return jsonify({"success": False, "message": "Аккаунт заблокирован администратором"})
            session["user_id"] = user.id
            user.otp_code = None
            db.session.commit()
            return jsonify({"success": True})

        return jsonify({"success": False, "message": "Неверный код"})

    @app.route("/api/password-login", methods=["POST"])
    def password_login():
        data = request.get_json(silent=True) or {}
        login = data.get("login", "").strip()
        password = data.get("password", "")
        user = find_user_for_password_login(login)

        if not password_matches(user, password):
            return jsonify({"success": False, "message": "Неверный email или пароль"}), 401
        if user.is_blocked:
            return jsonify({"success": False, "message": "Аккаунт заблокирован администратором"}), 403

        session["user_id"] = user.id
        return jsonify({"success": True})

    @app.route("/api/account/password-code", methods=["POST"])
    def account_password_code():
        current_user = get_current_user()
        if not current_user:
            return jsonify({"success": False, "message": "Сначала войдите в аккаунт"}), 401

        email = (current_user.email or current_user.identifier or "").strip().lower()
        if not is_email_identifier(email):
            return jsonify({"success": False, "message": "К аккаунту не привязан email"}), 400
        if current_user.is_blocked:
            return jsonify({"success": False, "message": "Аккаунт заблокирован администратором"}), 403

        code = str(secrets.randbelow(9000) + 1000)
        now = datetime.utcnow()
        email_code = db.session.execute(
            select(EmailLoginCode).where(EmailLoginCode.user_id == current_user.id)
        ).scalar_one_or_none()

        if not email_code:
            email_code = EmailLoginCode(
                user_id=current_user.id,
                email=email,
                code=code,
                expires_at=now + timedelta(minutes=10),
            )
            db.session.add(email_code)

        retry_after = get_retry_after(email_code.sent_at)
        if retry_after > 0:
            return jsonify({
                "success": False,
                "message": f"Повторно запросить код можно через {retry_after} сек.",
                "retry_after": retry_after,
            }), 429

        email_code.email = email
        email_code.code = code
        email_code.expires_at = now + timedelta(minutes=10)
        email_code.sent_at = now
        db.session.commit()

        try:
            send_email_code(email, code, get_email_code_subject("account_password_change"))
        except Exception as error:
            db.session.rollback()
            print(f"Ошибка отправки кода смены пароля: {error}")
            return jsonify({"success": False, "message": "Не удалось отправить код на email"}), 500

        return jsonify({"success": True, "email": email, "message": "Код для смены пароля отправлен на email"})

    @app.route("/api/reset-password", methods=["POST"])
    def reset_password():
        data = request.get_json(silent=True) or {}
        email = data.get("email", "").strip().lower()
        password = data.get("password", "")
        confirm_password = data.get("confirm_password", "")
        current_user = get_current_user()
        user = db.session.execute(select(User).where(User.email == email)).scalar_one_or_none()

        if not user:
            return jsonify({"success": False, "message": "Пользователь с таким email не найден"}), 404
        if (
            not current_user
            or current_user.id != user.id
            or session.get("password_reset_verified_email") != email
        ):
            return jsonify({"success": False, "message": "Сначала подтвердите код из email"}), 403
        if user.is_blocked:
            return jsonify({"success": False, "message": "Аккаунт заблокирован администратором"}), 403
        password_error = validate_new_password(password)
        if password_error:
            return jsonify({"success": False, "message": password_error}), 400
        if password != confirm_password:
            return jsonify({"success": False, "message": "Пароли не совпадают."}), 400

        user.password_hash = generate_password_hash(password)
        user.identifier = email
        user.email = email
        db.session.commit()
        session.pop("password_reset_verified_email", None)
        session["user_id"] = user.id
        return jsonify({"success": True})

    @app.route("/api/register", methods=["POST"])
    def api_register():
        if get_current_user():
            return jsonify({"success": True})

        data = request.get_json(silent=True) or {}
        email = data.get("email", "").strip().lower()
        password = data.get("password", "")
        confirm_password = data.get("confirm_password", "")

        if not is_email_identifier(email):
            return jsonify({"success": False, "message": "Введите корректный email."}), 400
        password_error = validate_new_password(password)
        if password_error:
            return jsonify({"success": False, "message": password_error}), 400
        if password != confirm_password:
            return jsonify({"success": False, "message": "Пароли не совпадают."}), 400
        if find_user_for_password_login(email):
            return jsonify({"success": False, "message": "Пользователь с таким email уже существует."}), 409

        code = str(secrets.randbelow(9000) + 1000)
        now = datetime.utcnow()
        user = User(
            username=email,
            email=email,
            identifier=email,
            password_hash=generate_password_hash(password),
            role="user",
        )
        db.session.add(user)
        db.session.flush()
        db.session.add(EmailLoginCode(
            user_id=user.id,
            email=email,
            code=code,
            expires_at=now + timedelta(minutes=10),
            sent_at=now,
        ))

        try:
            send_email_code(email, code)
        except Exception as error:
            db.session.rollback()
            print(f"Ошибка отправки кода регистрации: {error}")
            return jsonify({"success": False, "message": "Не удалось отправить код на email"}), 500

        db.session.commit()
        return jsonify({"success": True, "message": "Код подтверждения отправлен на email"})

    @app.route("/logout", methods=["POST"])
    def logout():
        session.pop("user_id", None)
        flash("Вы вышли из аккаунта.", "success")
        return redirect(url_for("index"))

    @app.route("/services/<service_slug>")
    def service_detail(service_slug):
        service = SERVICES.get(service_slug)
        if not service:
            return redirect(url_for("index") + "#about")

        current_user = get_current_user()
        related_query = select(Property).where(Property.is_published == 1)
        if not can_view_premium_properties(current_user):
            related_query = related_query.where(
                (Property.premium_only == 0) |
                (Property.premium_available_at <= datetime.utcnow())
            )
        related_properties = db.session.execute(
            related_query.order_by(Property.price).limit(3)
        ).scalars().all()

        return render_template(
            "service_detail.html",
            service=service,
            service_slug=service_slug,
            related_properties=related_properties,
            favorite_property_ids=get_favorite_property_ids(get_current_user()),
        )

    @app.route("/selection-request", methods=["POST"])
    def create_selection_request():
        current_user = get_current_user()
        if not current_user:
            return redirect(url_for("index"))

        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        phone_digits = get_digits(phone)

        if not is_valid_display_name(name) or len(phone_digits) != 11 or not phone_digits.startswith("7"):
            flash("Введите имя до 32 символов и корректный номер телефона для заявки.", "error")
            return redirect(url_for("index"))

        current_user.display_name = current_user.display_name or name
        current_user.phone = phone
        db.session.add(SelectionRequest(user_id=current_user.id, name=name, phone=phone, status="Новая"))
        db.session.commit()
        flash("Заявка на подбор отправлена. Менеджер DomCore свяжется с вами.", "success")
        return redirect(url_for("account", tab="applications"))

    @app.route("/account")
    def account():
        current_user = get_current_user()
        if not current_user:
            return redirect(url_for("index"))

        active_tab = request.args.get("tab", "favorites")
        if active_tab not in {"favorites", "applications", "premium", "settings"}:
            active_tab = "favorites"

        favorites = db.session.execute(
            select(Favorite).where(Favorite.user_id == current_user.id).order_by(Favorite.created_at.desc())
        ).scalars().all()
        applications = db.session.execute(
            select(UserApplication)
            .where(
                UserApplication.user_id == current_user.id,
                UserApplication.status != "Отменена",
            )
            .order_by(UserApplication.created_at.desc())
        ).scalars().all()
        selection_requests = db.session.execute(
            select(SelectionRequest)
            .where(
                SelectionRequest.user_id == current_user.id,
                SelectionRequest.status != "Отменена",
            )
            .order_by(SelectionRequest.created_at.desc())
        ).scalars().all()
        viewing_appointments = db.session.execute(
            select(ViewingAppointment)
            .where(
                ViewingAppointment.user_id == current_user.id,
                ViewingAppointment.status != "Отменена",
            )
            .order_by(ViewingAppointment.appointment_at.desc())
        ).scalars().all()

        return render_template(
            "account.html",
            favorites=favorites,
            applications=applications,
            selection_requests=selection_requests,
            viewing_appointments=viewing_appointments,
            categories=db.session.execute(select(Category).order_by(Category.name)).scalars().all(),
            preference=get_user_preference(current_user),
            recommendations=get_recommendations_for_user(current_user),
            preference_weight=get_preference_match_weight(get_user_preference(current_user)),
            minimum_preference_weight=MIN_RECOMMENDATION_PROFILE_WEIGHT,
            premium_price=PREMIUM_PRICE,
            premium_days=PREMIUM_DAYS,
            is_premium=is_premium_user(current_user),
            payment_orders=db.session.execute(
                select(PaymentOrder)
                .where(PaymentOrder.user_id == current_user.id)
                .order_by(PaymentOrder.created_at.desc())
            ).scalars().all(),
            active_tab=active_tab,
            favorite_count=len(favorites),
            application_count=len(applications) + len(selection_requests) + len(viewing_appointments),
        )

    @app.route("/account/preferences", methods=["POST"])
    def update_account_preferences():
        current_user = get_current_user()
        if not current_user:
            return redirect(url_for("index"))

        preference = get_user_preference(current_user)
        if not preference:
            preference = UserPreference(user_id=current_user.id)
            db.session.add(preference)

        category_id = request.form.get("category_id", type=int)
        rooms = request.form.get("rooms", type=int)
        price_from = normalize_numeric_filter(request.form.get("price_from", ""))
        price_to = normalize_numeric_filter(request.form.get("price_to", ""))
        min_area_raw = request.form.get("min_area", "").replace(",", ".").strip()

        preference.deal_type = request.form.get("deal_type", "").strip() or None
        preference.category_id = category_id if category_id and db.session.get(Category, category_id) else None
        preference.rooms = rooms if rooms and rooms > 0 else None
        preference.price_from = int(price_from) if price_from else None
        preference.price_to = int(price_to) if price_to else None
        preference.location = request.form.get("location", "").strip() or None
        try:
            preference.min_area = float(min_area_raw) if min_area_raw else None
        except ValueError:
            preference.min_area = None

        db.session.commit()
        flash("Анкета подбора обновлена. Мы пересчитали подходящие объекты.", "success")
        return redirect(url_for("account", tab="selection"))

    @app.route("/account/preferences/reset", methods=["POST"])
    def reset_account_preferences():
        current_user = get_current_user()
        if not current_user:
            return redirect(url_for("index"))

        preference = get_user_preference(current_user)
        if preference:
            db.session.delete(preference)
            db.session.commit()
            flash("Анкета подбора очищена.", "success")
        else:
            flash("Анкета подбора уже пустая.", "success")

        return redirect(url_for("account", tab="selection"))

    @app.route("/account/premium/pay", methods=["POST"])
    def pay_premium():
        current_user = get_current_user()
        if not current_user:
            return redirect(url_for("index"))
        if current_user.is_blocked:
            flash("Аккаунт заблокирован администратором.", "error")
            return redirect(url_for("account", tab="premium"))

        now = datetime.utcnow()
        start_date = current_user.premium_until if is_premium_user(current_user) else now
        current_user.premium_until = start_date + timedelta(days=PREMIUM_DAYS)
        db.session.add(PaymentOrder(
            user_id=current_user.id,
            service_name=f"{PREMIUM_SERVICE_NAME} на {PREMIUM_DAYS} дней",
            amount=PREMIUM_PRICE,
            status="Оплачено",
        ))
        db.session.commit()
        flash("Премиум-доступ активирован. Заявки будут отмечаться как приоритетные.", "success")
        return redirect(url_for("account", tab="premium"))

    @app.route("/account/settings", methods=["POST"])
    def update_account_settings():
        current_user = get_current_user()
        if not current_user:
            return redirect(url_for("index"))

        display_name = request.form.get("display_name", "").strip()
        phone = request.form.get("phone", "").strip()
        phone_digits = get_digits(phone)

        if display_name and len(display_name) > MAX_DISPLAY_NAME_LENGTH:
            flash("Имя для отображения должно быть не длиннее 32 символов.", "error")
            return redirect(url_for("account", tab="settings"))

        if phone and (len(phone_digits) != 11 or not phone_digits.startswith("7")):
            flash("Введите корректный номер телефона в формате +7 (000) 000-00-00.", "error")
            return redirect(url_for("account", tab="settings"))

        current_user.display_name = display_name or None
        current_user.phone = phone or None
        db.session.commit()
        flash("Настройки сохранены.", "success")
        return redirect(url_for("account", tab="settings"))

    @app.route("/application/<int:property_id>", methods=["POST"])
    def create_application(property_id):
        current_user = get_current_user()
        if not current_user:
            return redirect(url_for("index"))

        property_item = db.get_or_404(Property, property_id)
        application_type = request.form.get("application_type", "interest")
        offer_price = request.form.get("offer_price", "").strip() or None
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        phone_digits = get_digits(phone)
        messages = {
            "phone": "Запрос телефона по объекту",
            "message": "Заявка по объекту",
            "offer": "Предложение своей цены",
        }

        if application_type == "phone":
            if not is_valid_display_name(name) or len(phone_digits) != 11 or not phone_digits.startswith("7"):
                flash("Введите имя до 32 символов и корректный номер телефона для заявки.", "error")
                return redirect(url_for("property_detail", property_id=property_item.id))

            current_user.display_name = current_user.display_name or name
            current_user.phone = phone

        db.session.add(UserApplication(
            user_id=current_user.id,
            property_id=property_item.id,
            application_type=application_type,
            message=messages.get(application_type, "Интерес к объекту"),
            offer_price=offer_price,
            status="Новая",
        ))
        db.session.commit()
        flash("Заявка создана и сохранена в вашем кабинете.", "success")
        return redirect(url_for("account", tab="applications"))

    @app.route("/property/<int:property_id>/viewing-appointment", methods=["POST"])
    def create_viewing_appointment(property_id):
        current_user = get_current_user()
        if not current_user:
            return redirect(url_for("index"))
        if not is_premium_user(current_user):
            flash("Бронирование просмотра доступно только с премиум-доступом.", "error")
            return redirect(url_for("property_detail", property_id=property_id))

        property_item = db.get_or_404(Property, property_id)
        if not property_item.is_published and current_user.role != "admin":
            return redirect(url_for("index"))
        if is_property_premium_locked(property_item, current_user):
            return redirect(url_for("index"))

        date_value = request.form.get("appointment_date", "").strip()
        time_value = request.form.get("appointment_time", "").strip()
        try:
            appointment_at = datetime.strptime(f"{date_value} {time_value}", "%Y-%m-%d %H:%M")
        except ValueError:
            flash("Выберите дату и время просмотра.", "error")
            return redirect(url_for("property_detail", property_id=property_item.id))

        if appointment_at <= datetime.utcnow():
            flash("Выберите будущую дату и время просмотра.", "error")
            return redirect(url_for("property_detail", property_id=property_item.id))

        db.session.add(ViewingAppointment(
            user_id=current_user.id,
            property_id=property_item.id,
            appointment_at=appointment_at,
            status="Новая",
        ))
        db.session.commit()
        flash("Время просмотра забронировано. Менеджер подтвердит запись.", "success")
        return redirect(url_for("account", tab="applications"))

    @app.route("/account/applications/<int:application_id>/cancel", methods=["POST"])
    def cancel_application(application_id):
        current_user = get_current_user()
        if not current_user:
            return redirect(url_for("index"))

        application = db.get_or_404(UserApplication, application_id)
        if application.user_id != current_user.id:
            flash("Эта заявка недоступна для вашего аккаунта.", "error")
            return redirect(url_for("account", tab="applications"))

        if application.status != "Закрыта":
            application.status = "Отменена"
            db.session.commit()
            flash("Заявка отменена.", "success")

        return redirect(url_for("account", tab="applications"))

    @app.route("/account/viewing-appointments/<int:appointment_id>/cancel", methods=["POST"])
    def cancel_viewing_appointment(appointment_id):
        current_user = get_current_user()
        if not current_user:
            return redirect(url_for("index"))

        appointment = db.get_or_404(ViewingAppointment, appointment_id)
        if appointment.user_id != current_user.id:
            flash("Это бронирование недоступно для вашего аккаунта.", "error")
            return redirect(url_for("account", tab="applications"))

        if appointment.status != "Закрыта":
            appointment.status = "Отменена"
            appointment.updated_at = datetime.utcnow()
            db.session.commit()
            flash("Бронирование просмотра отменено.", "success")

        return redirect(url_for("account", tab="applications"))

    @app.route("/account/selection-requests/<int:request_id>/cancel", methods=["POST"])
    def cancel_selection_request(request_id):
        current_user = get_current_user()
        if not current_user:
            return redirect(url_for("index"))

        selection_request = db.get_or_404(SelectionRequest, request_id)
        if selection_request.user_id != current_user.id:
            flash("Эта заявка недоступна для вашего аккаунта.", "error")
            return redirect(url_for("account", tab="applications"))

        if selection_request.status != "Закрыта":
            selection_request.status = "Отменена"
            db.session.commit()
            flash("Заявка на подбор отменена.", "success")

        return redirect(url_for("account", tab="applications"))

    @app.route("/favorite/<int:property_id>", methods=["POST"])
    def toggle_favorite(property_id):
        current_user = get_current_user()
        if not current_user:
            if request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return jsonify({"success": False, "message": "Нужно войти в аккаунт"}), 401
            return redirect(url_for("index"))

        db.get_or_404(Property, property_id)
        favorite = db.session.execute(
            select(Favorite).where(Favorite.user_id == current_user.id, Favorite.property_id == property_id)
        ).scalar_one_or_none()

        if favorite:
            db.session.delete(favorite)
            is_favorite = False
            flash("Объект удален из избранного.", "success")
        else:
            db.session.add(Favorite(user_id=current_user.id, property_id=property_id))
            is_favorite = True
            flash("Объект добавлен в избранное.", "success")

        db.session.commit()
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"success": True, "is_favorite": is_favorite})

        return redirect(request.referrer or url_for("account"))

    @app.route("/")
    def index():
        current_user = get_current_user()
        selected_deal_type = request.args.get("deal_type", "all")
        selected_category = request.args.get("category", "all")
        selected_rooms = request.args.get("rooms", "all")
        selected_location = request.args.get("location", "").strip()
        selected_price_from = request.args.get("price_from", "")
        selected_price = request.args.get("price", "")
        page = request.args.get("page", 1, type=int)
        normalized_price_from = normalize_numeric_filter(selected_price_from)
        normalized_price = normalize_numeric_filter(selected_price)

        query = select(Property).join(Category).where(Property.is_published == 1)
        if not can_view_premium_properties(current_user):
            query = query.where(
                (Property.premium_only == 0) |
                (Property.premium_available_at <= datetime.utcnow())
            )

        if selected_deal_type != "all":
            query = query.where(Property.deal_type == selected_deal_type)
        if selected_category != "all":
            query = query.where(Category.slug == selected_category)
        if selected_rooms and selected_rooms != "all" and selected_rooms.isdigit():
            rooms_value = int(selected_rooms)
            query = query.where(Property.rooms >= rooms_value) if rooms_value >= 4 else query.where(Property.rooms == rooms_value)
        if selected_location:
            query = query.where(Property.location.ilike(f"%{selected_location}%"))
        if normalized_price_from:
            query = query.where(Property.price >= int(normalized_price_from))
        if normalized_price:
            query = query.where(Property.price <= int(normalized_price))

        pagination = db.paginate(query.order_by(Property.price), page=page, per_page=8)
        categories = db.session.execute(select(Category).order_by(Category.name)).scalars().all()
        max_price_db = db.session.execute(select(func.max(Property.price))).scalar() or 0
        location_suggestions = build_location_suggestions()

        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({
                "html": render_template(
                    "_catalog_results.html",
                    properties=pagination.items,
                    pagination=pagination,
                    selected_deal_type=selected_deal_type,
                    selected_category=selected_category,
                    selected_rooms=selected_rooms,
                    selected_location=selected_location,
                    selected_price_from=selected_price_from,
                    selected_price=selected_price,
                    favorite_property_ids=get_favorite_property_ids(current_user),
                ),
                "url": url_for(
                    "index",
                    deal_type=selected_deal_type,
                    category=selected_category,
                    rooms=selected_rooms,
                    location=selected_location,
                    price_from=selected_price_from,
                    price=selected_price,
                    page=page,
                ),
            })

        return render_template(
            "index.html",
            categories=categories,
            properties=pagination.items,
            selected_deal_type=selected_deal_type,
            selected_category=selected_category,
            selected_rooms=selected_rooms,
            selected_location=selected_location,
            selected_price_from=selected_price_from,
            selected_price=selected_price,
            max_price_db=max_price_db,
            location_suggestions=location_suggestions,
            pagination=pagination,
            favorite_property_ids=get_favorite_property_ids(current_user),
        )

    @app.route("/property/<int:property_id>")
    def property_detail(property_id):
        current_user = get_current_user()
        property_item = db.get_or_404(Property, property_id)
        if not property_item.is_published and not (current_user and current_user.role == "admin"):
            return redirect(url_for("index"))
        if is_property_premium_locked(property_item, current_user):
            return redirect(url_for("index"))

        similar_query = select(Property).where(
            Property.category_id == property_item.category_id,
            Property.id != property_item.id,
            Property.is_published == 1,
        )
        if not can_view_premium_properties(current_user):
            similar_query = similar_query.where(
                (Property.premium_only == 0) |
                (Property.premium_available_at <= datetime.utcnow())
            )
        similar_properties = db.session.execute(
            similar_query.order_by(Property.price).limit(3)
        ).scalars().all()
        price_per_meter = round(property_item.price / property_item.area) if property_item.area else 0

        return render_template(
            "property_detail.html",
            property=property_item,
            similar_properties=similar_properties,
            price_per_meter=price_per_meter,
            favorite_property_ids=get_favorite_property_ids(current_user),
        )

    @app.route("/admin")
    def admin_dashboard():
        if not require_admin():
            return redirect(url_for("index"))

        all_properties = db.session.execute(select(Property).order_by(Property.id.desc())).scalars().all()
        property_pagination, property_filters = get_admin_property_pagination()
        all_applications = db.session.execute(select(UserApplication)).scalars().all()
        all_selection_requests = db.session.execute(select(SelectionRequest)).scalars().all()
        all_viewing_appointments = db.session.execute(select(ViewingAppointment)).scalars().all()
        applications, selection_requests, viewing_appointments, application_filter_number = get_admin_application_lists()
        users, user_filter_id = get_admin_users()
        all_users = db.session.execute(select(User)).scalars().all()
        published_count = sum(1 for property_item in all_properties if property_item.is_published)
        new_applications_count = sum(1 for application in all_applications if application.status == "Новая")
        new_selection_count = sum(1 for request_item in all_selection_requests if request_item.status == "Новая")
        new_viewing_count = sum(1 for appointment in all_viewing_appointments if appointment.status == "Новая")

        return render_template(
            "admin.html",
            properties=property_pagination.items,
            property_pagination=property_pagination,
            property_filters=property_filters,
            applications=applications,
            selection_requests=selection_requests,
            viewing_appointments=viewing_appointments,
            users=users,
            stats={
                "properties": len(all_properties),
                "published": published_count,
                "drafts": len(all_properties) - published_count,
                "users": len(all_users),
                "admins": sum(1 for user in all_users if user.role == "admin"),
                "blocked": sum(1 for user in all_users if user.is_blocked),
                "applications": len(all_applications) + len(all_selection_requests) + len(all_viewing_appointments),
                "new_applications": new_applications_count + new_selection_count + new_viewing_count,
            },
            demand_analytics=build_demand_analytics(),
            user_filter_id=user_filter_id,
            application_filter_number=application_filter_number,
            application_statuses=APPLICATION_STATUSES,
            categories=db.session.execute(select(Category).order_by(Category.name)).scalars().all(),
            edit_property=None,
        )

    @app.route("/admin/properties/new", methods=["POST"])
    def admin_create_property():
        if not require_admin():
            return redirect(url_for("index"))

        data, errors = parse_property_form(request.form)
        if errors:
            for error in errors:
                flash(error, "error")
            return redirect(url_for("admin_dashboard"))

        property_item = Property(**data)
        if property_item.premium_only:
            property_item.premium_available_at = datetime.utcnow() + timedelta(days=PREMIUM_EARLY_ACCESS_DAYS)
        db.session.add(property_item)
        db.session.flush()
        save_property_images(property_item, request.files.getlist("images"))
        db.session.commit()
        flash("Объект добавлен в каталог.", "success")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/properties/<int:property_id>/edit", methods=["GET", "POST"])
    def admin_edit_property(property_id):
        if not require_admin():
            return redirect(url_for("index"))

        property_item = db.get_or_404(Property, property_id)
        if request.method == "POST":
            data, errors = parse_property_form(request.form)
            if errors:
                for error in errors:
                    flash(error, "error")
            else:
                apply_property_form(property_item, data)
                save_property_images(property_item, request.files.getlist("images"))
                db.session.commit()
                flash("Объект обновлен.", "success")
                return redirect(url_for("admin_dashboard"))

        all_properties = db.session.execute(select(Property).order_by(Property.id.desc())).scalars().all()
        property_pagination, property_filters = get_admin_property_pagination()
        all_applications = db.session.execute(select(UserApplication)).scalars().all()
        all_selection_requests = db.session.execute(select(SelectionRequest)).scalars().all()
        all_viewing_appointments = db.session.execute(select(ViewingAppointment)).scalars().all()
        applications, selection_requests, viewing_appointments, application_filter_number = get_admin_application_lists()
        users, user_filter_id = get_admin_users()
        all_users = db.session.execute(select(User)).scalars().all()
        published_count = sum(1 for item in all_properties if item.is_published)
        return render_template(
            "admin.html",
            properties=property_pagination.items,
            property_pagination=property_pagination,
            property_filters=property_filters,
            applications=applications,
            selection_requests=selection_requests,
            viewing_appointments=viewing_appointments,
            users=users,
            stats={
                "properties": len(all_properties),
                "published": published_count,
                "drafts": len(all_properties) - published_count,
                "users": len(all_users),
                "admins": sum(1 for user in all_users if user.role == "admin"),
                "blocked": sum(1 for user in all_users if user.is_blocked),
                "applications": len(all_applications) + len(all_selection_requests) + len(all_viewing_appointments),
                "new_applications": sum(1 for application in all_applications if application.status == "Новая") + sum(1 for item in all_selection_requests if item.status == "Новая") + sum(1 for appointment in all_viewing_appointments if appointment.status == "Новая"),
            },
            demand_analytics=build_demand_analytics(),
            user_filter_id=user_filter_id,
            application_filter_number=application_filter_number,
            application_statuses=APPLICATION_STATUSES,
            categories=db.session.execute(select(Category).order_by(Category.name)).scalars().all(),
            edit_property=property_item,
        )

    @app.route("/admin/properties/<int:property_id>/publish", methods=["POST"])
    def admin_toggle_property_publish(property_id):
        if not require_admin():
            return redirect(url_for("index"))

        property_item = db.get_or_404(Property, property_id)
        property_item.is_published = 0 if property_item.is_published else 1
        db.session.commit()
        flash("Статус публикации объекта обновлен.", "success")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/properties/<int:property_id>/delete", methods=["POST"])
    def admin_delete_property(property_id):
        if not require_admin():
            return redirect(url_for("index"))

        property_item = db.get_or_404(Property, property_id)
        for image in list(property_item.images):
            delete_property_image_file(image)
        db.session.execute(db.delete(Favorite).where(Favorite.property_id == property_item.id))
        db.session.execute(db.delete(UserApplication).where(UserApplication.property_id == property_item.id))
        db.session.execute(db.delete(ViewingAppointment).where(ViewingAppointment.property_id == property_item.id))
        db.session.delete(property_item)
        db.session.commit()
        flash("Объект удален из каталога.", "success")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/property-images/<int:image_id>/delete", methods=["POST"])
    def admin_delete_property_image(image_id):
        if not require_admin():
            return redirect(url_for("index"))

        image = db.get_or_404(PropertyImage, image_id)
        property_id = image.property_id
        delete_property_image_file(image)
        db.session.delete(image)
        db.session.commit()
        flash("Изображение объекта удалено.", "success")
        return redirect(url_for("admin_edit_property", property_id=property_id))

    @app.route("/admin/applications/<int:application_id>/status", methods=["POST"])
    def admin_update_application_status(application_id):
        if not require_admin():
            return redirect(url_for("index"))

        application = db.get_or_404(UserApplication, application_id)
        status = request.form.get("status", "Новая")
        application.status = status if status in APPLICATION_STATUSES else "Новая"
        application.admin_comment = request.form.get("admin_comment", "").strip() or None
        application.updated_at = datetime.utcnow()
        db.session.commit()
        flash("Статус заявки обновлен.", "success")
        return redirect(url_for("admin_dashboard") + "#admin-applications")

    @app.route("/admin/selection-requests/<int:request_id>/status", methods=["POST"])
    def admin_update_selection_status(request_id):
        if not require_admin():
            return redirect(url_for("index"))

        selection_request = db.get_or_404(SelectionRequest, request_id)
        status = request.form.get("status", "Новая")
        selection_request.status = status if status in APPLICATION_STATUSES else "Новая"
        selection_request.admin_comment = request.form.get("admin_comment", "").strip() or None
        selection_request.updated_at = datetime.utcnow()
        db.session.commit()
        flash("Статус заявки на подбор обновлен.", "success")
        return redirect(url_for("admin_dashboard") + "#admin-applications")

    @app.route("/admin/viewing-appointments/<int:appointment_id>/status", methods=["POST"])
    def admin_update_viewing_appointment_status(appointment_id):
        if not require_admin():
            return redirect(url_for("index"))

        appointment = db.get_or_404(ViewingAppointment, appointment_id)
        status = request.form.get("status", "Новая")
        appointment.status = status if status in APPLICATION_STATUSES else "Новая"
        appointment.admin_comment = request.form.get("admin_comment", "").strip() or None
        appointment.updated_at = datetime.utcnow()
        db.session.commit()
        flash("Статус бронирования обновлен.", "success")
        return redirect(url_for("admin_dashboard") + "#admin-applications")

    @app.route("/admin/users/<int:user_id>/role", methods=["POST"])
    def admin_update_user_role(user_id):
        current_admin = require_admin()
        if not current_admin:
            return redirect(url_for("index"))

        user = db.get_or_404(User, user_id)
        new_role = request.form.get("role", "user")
        if new_role not in {"user", "admin"}:
            flash("Некорректная роль пользователя.", "error")
            return redirect(url_for("admin_dashboard"))
        if user.role == "admin" and new_role != "admin":
            flash("Нельзя снять роль администратора с административного аккаунта.", "error")
            return redirect(url_for("admin_dashboard"))

        user.role = new_role
        if new_role == "admin":
            user.is_blocked = 0
        db.session.commit()
        flash("Роль пользователя обновлена.", "success")
        return redirect(url_for("admin_dashboard"))

    @app.route("/admin/users/<int:user_id>/block", methods=["POST"])
    def admin_toggle_user_block(user_id):
        current_admin = require_admin()
        if not current_admin:
            return redirect(url_for("index"))

        user = db.get_or_404(User, user_id)
        if user.role == "admin":
            flash("Нельзя заблокировать административный аккаунт.", "error")
            return redirect(url_for("admin_dashboard"))

        user.is_blocked = 0 if user.is_blocked else 1
        db.session.commit()
        flash("Статус пользователя обновлен.", "success")
        return redirect(url_for("admin_dashboard"))

    return app


app = create_app()


def initialize_database():
    initialize_database_for_app(app)


if __name__ == "__main__":
    initialize_database()
    app.run(debug=True)
