import unittest
from datetime import datetime, timedelta

from app import create_app, get_property_match_result
from database_utils import initialize_database
from extensions import db
from models import EmailLoginCode, Favorite, PaymentOrder, Property, SelectionRequest, User, UserApplication, UserPreference, ViewingAppointment


class SmokeTestConfig:
    TESTING = True
    SECRET_KEY = "test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_TRACK_MODIFICATIONS = False


class DomCoreSmokeTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(SmokeTestConfig)
        initialize_database(self.app)
        self.client = self.app.test_client()

    def test_public_pages_open(self):
        for path in ["/", "/property/1", "/services/sell"]:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                html = response.get_data(as_text=True)
                self.assertIn("DomCore", html)

    def test_home_catalog_does_not_show_smart_match_badges(self):
        with self.app.app_context():
            user = User(username="catalog-client", password_hash="test", role="user")
            property_item = Property.query.first()
            db.session.add(user)
            db.session.flush()
            db.session.add(UserPreference(
                user_id=user.id,
                deal_type=property_item.deal_type,
                category_id=property_item.category_id,
                rooms=property_item.rooms,
                price_to=property_item.price + 100000,
                location=property_item.location.split(",")[0],
                min_area=max(property_item.area - 1, 1),
            ))
            db.session.commit()
            user_id = user.id

        with self.client.session_transaction() as session:
            session["user_id"] = user_id

        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Подходит на", response.get_data(as_text=True))

    def test_account_requires_login(self):
        response = self.client.get("/account")
        self.assertEqual(response.status_code, 302)

    def test_admin_dashboard_requires_admin(self):
        response = self.client.get("/admin")
        self.assertEqual(response.status_code, 302)

    def test_admin_can_create_property(self):
        with self.app.app_context():
            admin = User.query.filter_by(username="admin").one()
            category_id = Property.query.first().category_id

        with self.client.session_transaction() as session:
            session["user_id"] = admin.id

        response = self.client.post(
            "/admin/properties/new",
            data={
                "title": "Тестовый объект",
                "deal_type": "Продажа",
                "category_id": str(category_id),
                "price": "5500000",
                "area": "45",
                "rooms": "2",
                "location": "Челябинск, тестовый район",
                "description": "Описание тестового объекта.",
                "image_class": "image-one",
                "is_published": "on",
            },
            follow_redirects=True,
        )

        self.assertEqual(response.status_code, 200)
        with self.app.app_context():
            self.assertIsNotNone(Property.query.filter_by(title="Тестовый объект").first())

    def test_admin_email_password_login_and_user_management(self):
        with self.app.app_context():
            user = User(username="managed-client", password_hash="test", role="user")
            db.session.add(user)
            db.session.commit()
            user_id = user.id

        login_response = self.client.post(
            "/api/password-login",
            json={"login": "admin@gmail.com", "password": "admin"},
        )
        self.assertEqual(login_response.status_code, 200)

        dashboard_response = self.client.get("/admin")
        self.assertEqual(dashboard_response.status_code, 200)
        dashboard_html = dashboard_response.get_data(as_text=True)
        self.assertIn(f"user_{user_id}", dashboard_html)
        self.assertNotIn("managed-client", dashboard_html)

        block_response = self.client.post(
            f"/admin/users/{user_id}/block",
            follow_redirects=True,
        )
        role_response = self.client.post(
            f"/admin/users/{user_id}/role",
            data={"role": "admin"},
            follow_redirects=True,
        )

        self.assertEqual(role_response.status_code, 200)
        self.assertEqual(block_response.status_code, 200)
        with self.app.app_context():
            user = db.session.get(User, user_id)
            self.assertEqual(user.role, "admin")
            self.assertEqual(user.is_blocked, 0)

    def test_admin_accounts_are_protected_from_role_downgrade_and_block(self):
        with self.app.app_context():
            admin = User.query.filter_by(username="admin").one()
            admin_id = admin.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id

        role_response = self.client.post(
            f"/admin/users/{admin_id}/role",
            data={"role": "user"},
            follow_redirects=True,
        )
        block_response = self.client.post(
            f"/admin/users/{admin_id}/block",
            follow_redirects=True,
        )

        self.assertEqual(role_response.status_code, 200)
        self.assertEqual(block_response.status_code, 200)
        with self.app.app_context():
            admin = db.session.get(User, admin_id)
            self.assertEqual(admin.role, "admin")
            self.assertEqual(admin.is_blocked, 0)

    def test_admin_user_search_by_id(self):
        with self.app.app_context():
            admin = User.query.filter_by(username="admin").one()
            user = User(username="search-client", password_hash="test", role="user")
            db.session.add(user)
            db.session.commit()
            admin_id = admin.id
            user_id = user.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id

        response = self.client.get(f"/admin?user_id={user_id}")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn(f"user_{user_id}", html)
        self.assertNotIn("search-client", html)

    def test_password_login_api_accepts_admin_email(self):
        response = self.client.post(
            "/api/password-login",
            json={"login": "admin@gmail.com", "password": "admin"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["success"])

    def test_email_login_code_is_linked_to_user(self):
        response = self.client.post(
            "/api/send-code",
            json={"identifier": "client@example.com"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["success"])
        with self.app.app_context():
            user = User.query.filter_by(email="client@example.com").one()
            email_code = EmailLoginCode.query.filter_by(user_id=user.id).one()
            self.assertEqual(email_code.email, user.email)

    def test_registration_requires_email_code_confirmation(self):
        response = self.client.post(
            "/api/register",
            json={
                "email": "new-client@example.com",
                "password": "Client123",
                "confirm_password": "Client123",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["success"])
        with self.app.app_context():
            user = User.query.filter_by(email="new-client@example.com").one()
            email_code = EmailLoginCode.query.filter_by(user_id=user.id).one()
            code = email_code.code

        verify_response = self.client.post(
            "/api/verify-code",
            json={"identifier": "new-client@example.com", "code": code},
        )

        self.assertEqual(verify_response.status_code, 200)
        self.assertTrue(verify_response.get_json()["success"])
        with self.app.app_context():
            self.assertIsNone(EmailLoginCode.query.filter_by(email="new-client@example.com").first())

    def test_user_can_reset_password_after_email_code(self):
        with self.app.app_context():
            user = User(
                username="reset-client@example.com",
                email="reset-client@example.com",
                identifier="reset-client@example.com",
                password_hash="test",
                role="user",
            )
            db.session.add(user)
            db.session.commit()

        blocked_response = self.client.post(
            "/api/reset-password",
            json={
                "email": "reset-client@example.com",
                "password": "Newpass123",
                "confirm_password": "Newpass123",
            },
        )
        self.assertEqual(blocked_response.status_code, 403)

        send_response = self.client.post(
            "/api/account/password-code",
            json={},
        )
        self.assertEqual(send_response.status_code, 401)

        with self.app.app_context():
            user = User.query.filter_by(email="reset-client@example.com").one()
            user_id = user.id

        with self.client.session_transaction() as session:
            session["user_id"] = user_id

        send_response = self.client.post(
            "/api/account/password-code",
            json={},
        )
        self.assertEqual(send_response.status_code, 200)
        with self.app.app_context():
            user = User.query.filter_by(email="reset-client@example.com").one()
            code = EmailLoginCode.query.filter_by(user_id=user.id).one().code

        verify_response = self.client.post(
            "/api/verify-code",
            json={"identifier": "reset-client@example.com", "code": code, "purpose": "password_reset"},
        )
        self.assertEqual(verify_response.status_code, 200)
        reset_response = self.client.post(
            "/api/reset-password",
            json={
                "email": "reset-client@example.com",
                "password": "Newpass123",
                "confirm_password": "Newpass123",
            },
        )
        self.assertEqual(reset_response.status_code, 200)
        self.assertTrue(reset_response.get_json()["success"])

        self.client.post("/logout")
        login_response = self.client.post(
            "/api/password-login",
            json={"login": "reset-client@example.com", "password": "Newpass123"},
        )

        self.assertEqual(login_response.status_code, 200)
        self.assertTrue(login_response.get_json()["success"])

    def test_user_can_pay_for_premium_access(self):
        with self.app.app_context():
            user = User(username="premium-client", password_hash="test", role="user")
            db.session.add(user)
            db.session.commit()
            user_id = user.id

        with self.client.session_transaction() as session:
            session["user_id"] = user_id

        response = self.client.post("/account/premium/pay", follow_redirects=True)
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn("Премиум-доступ активирован", html)
        self.assertIn("Активен до", html)
        with self.app.app_context():
            user = db.session.get(User, user_id)
            self.assertIsNotNone(user.premium_until)
            self.assertEqual(PaymentOrder.query.filter_by(user_id=user_id).count(), 1)

    def test_premium_only_properties_are_visible_only_to_premium_users(self):
        with self.app.app_context():
            category_id = Property.query.first().category_id
            premium_property = Property(
                title="Закрытый премиум-объект",
                deal_type="Продажа",
                price=7200000,
                area=64,
                rooms=2,
                location="Челябинск, закрытая подборка",
                description="Объект доступен только премиум-клиентам.",
                image_class="image-one",
                is_published=1,
                premium_only=1,
                premium_available_at=datetime.utcnow() + timedelta(days=3),
                category_id=category_id,
            )
            premium_user = User(
                username="premium-catalog-client",
                password_hash="test",
                role="user",
                premium_until=datetime.utcnow() + timedelta(days=30),
            )
            db.session.add_all([premium_property, premium_user])
            db.session.commit()
            premium_property_id = premium_property.id
            premium_user_id = premium_user.id

        public_response = self.client.get("/")
        public_html = public_response.get_data(as_text=True)
        self.assertNotIn("Закрытый премиум-объект", public_html)

        direct_response = self.client.get(f"/property/{premium_property_id}")
        self.assertEqual(direct_response.status_code, 302)

        with self.client.session_transaction() as session:
            session["user_id"] = premium_user_id

        premium_response = self.client.get("/")
        premium_html = premium_response.get_data(as_text=True)
        self.assertIn("Закрытый премиум-объект", premium_html)
        self.assertIn("Ранний доступ", premium_html)

    def test_premium_early_access_opens_after_three_days(self):
        with self.app.app_context():
            category_id = Property.query.first().category_id
            property_item = Property(
                title="Премиум-объект после трех дней",
                deal_type="Продажа",
                price=8200000,
                area=70,
                rooms=3,
                location="Челябинск, открытая подборка",
                description="Тестовый текст описания",
                image_class="image-one",
                is_published=1,
                premium_only=1,
                premium_available_at=datetime.utcnow() - timedelta(minutes=1),
                category_id=category_id,
            )
            db.session.add(property_item)
            db.session.commit()
            property_id = property_item.id

        public_response = self.client.get("/")
        direct_response = self.client.get(f"/property/{property_id}")

        self.assertEqual(direct_response.status_code, 200)
        self.assertIn("Премиум-объект после трех дней", public_response.get_data(as_text=True))

    def test_match_result_explains_recommendation(self):
        with self.app.app_context():
            property_item = Property.query.first()
            preference = UserPreference(
                user_id=999,
                deal_type=property_item.deal_type,
                category_id=property_item.category_id,
                rooms=property_item.rooms,
                price_from=1000000,
                price_to=property_item.price + 100000,
                location=property_item.location.split(",")[0],
                min_area=max(property_item.area - 1, 1),
            )

            match = get_property_match_result(property_item, preference)

        self.assertIsNotNone(match)
        self.assertGreaterEqual(match["score"], 90)
        self.assertGreaterEqual(len(match["reasons"]), 4)

    def test_premium_user_can_book_viewing_time(self):
        with self.app.app_context():
            user = User(
                username="booking-client",
                password_hash="test",
                role="user",
                premium_until=datetime.utcnow() + timedelta(days=30),
            )
            property_item = Property.query.first()
            db.session.add(user)
            db.session.commit()
            user_id = user.id
            property_id = property_item.id

        with self.client.session_transaction() as session:
            session["user_id"] = user_id

        appointment_time = datetime.utcnow() + timedelta(days=2)
        response = self.client.post(
            f"/property/{property_id}/viewing-appointment",
            data={
                "appointment_date": appointment_time.strftime("%Y-%m-%d"),
                "appointment_time": appointment_time.strftime("%H:%M"),
            },
            follow_redirects=True,
        )
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn("Время просмотра забронировано", html)
        self.assertIn("Бронирование просмотра", html)
        with self.app.app_context():
            self.assertEqual(ViewingAppointment.query.filter_by(user_id=user_id).count(), 1)

    def test_admin_can_save_application_comment(self):
        with self.app.app_context():
            admin = User.query.filter_by(username="admin").one()
            user = User(username="comment-client", password_hash="test", role="user")
            property_item = Property.query.first()
            db.session.add(user)
            db.session.flush()
            application = UserApplication(
                user_id=user.id,
                property_id=property_item.id,
                application_type="message",
                message="Заявка по объекту",
                status="Новая",
            )
            selection_request = SelectionRequest(
                user_id=user.id,
                name="Виктор",
                phone="+7 (900) 111-22-33",
                status="Новая",
            )
            db.session.add_all([application, selection_request])
            db.session.commit()
            admin_id = admin.id
            application_id = application.id
            selection_request_id = selection_request.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id

        application_response = self.client.post(
            f"/admin/applications/{application_id}/status",
            data={"status": "В работе", "admin_comment": "Клиент ждет звонка после 18:00"},
            follow_redirects=True,
        )
        selection_response = self.client.post(
            f"/admin/selection-requests/{selection_request_id}/status",
            data={"status": "В работе", "admin_comment": "Подобрать варианты рядом с парком"},
            follow_redirects=True,
        )

        self.assertEqual(application_response.status_code, 200)
        self.assertEqual(selection_response.status_code, 200)
        with self.app.app_context():
            application = db.session.get(UserApplication, application_id)
            selection_request = db.session.get(SelectionRequest, selection_request_id)
            self.assertEqual(application.admin_comment, "Клиент ждет звонка после 18:00")
            self.assertEqual(selection_request.admin_comment, "Подобрать варианты рядом с парком")
            self.assertIsNotNone(application.updated_at)
            self.assertIsNotNone(selection_request.updated_at)

    def test_admin_can_fill_extended_property_specs(self):
        with self.app.app_context():
            admin = User.query.filter_by(username="admin").one()
            category_id = Property.query.first().category_id

        with self.client.session_transaction() as session:
            session["user_id"] = admin.id

        response = self.client.post(
            "/admin/properties/new",
            data={
                "title": "Квартира с расширенными параметрами",
                "deal_type": "Продажа",
                "category_id": str(category_id),
                "price": "6500000",
                "area": "52",
                "rooms": "2",
                "floor": "8",
                "total_floors": "16",
                "building_year": "2021",
                "building_type": "Монолитный",
                "renovation": "Современный ремонт",
                "balcony": "Лоджия",
                "location": "Челябинск, Академ Риверсайд",
                "description": "Объект с подробными характеристиками для карточки.",
                "image_class": "image-one",
                "is_published": "on",
            },
            follow_redirects=True,
        )

        self.assertEqual(response.status_code, 200)
        with self.app.app_context():
            property_item = Property.query.filter_by(title="Квартира с расширенными параметрами").one()
            self.assertEqual(property_item.floor, 8)
            self.assertEqual(property_item.total_floors, 16)
            self.assertEqual(property_item.building_year, 2021)
            self.assertEqual(property_item.building_type, "Монолитный")
            self.assertEqual(property_item.renovation, "Современный ремонт")
            self.assertEqual(property_item.balcony, "Лоджия")

    def test_admin_dashboard_shows_demand_analytics(self):
        with self.app.app_context():
            admin = User.query.filter_by(username="admin").one()
            user = User(username="demand-client", password_hash="test", role="user")
            property_item = Property.query.first()
            db.session.add(user)
            db.session.flush()
            db.session.add(Favorite(user_id=user.id, property_id=property_item.id))
            db.session.add(UserApplication(
                user_id=user.id,
                property_id=property_item.id,
                application_type="message",
                message="Заявка по объекту",
                status="Новая",
            ))
            db.session.commit()
            admin_id = admin.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id

        response = self.client.get("/admin")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("Аналитика спроса", html)
        self.assertIn("Самые востребованные объекты", html)

    def test_admin_dashboard_hides_demo_access_and_searches_applications(self):
        with self.app.app_context():
            admin = User.query.filter_by(username="admin").one()
            user = User(username="application-search-client", password_hash="test", role="user")
            property_item = Property.query.first()
            db.session.add(user)
            db.session.flush()
            application = UserApplication(
                user_id=user.id,
                property_id=property_item.id,
                application_type="message",
                message="Заявка по объекту",
                status="Новая",
            )
            db.session.add(application)
            db.session.commit()
            admin_id = admin.id
            application_id = application.id

        with self.client.session_transaction() as session:
            session["user_id"] = admin_id

        dashboard_response = self.client.get("/admin")
        search_response = self.client.get(f"/admin?application_number=%23A{application_id}")

        self.assertEqual(dashboard_response.status_code, 200)
        self.assertEqual(search_response.status_code, 200)
        dashboard_html = dashboard_response.get_data(as_text=True)
        search_html = search_response.get_data(as_text=True)
        self.assertNotIn("Демо-доступ", dashboard_html)
        self.assertNotIn("Пароль: admin", dashboard_html)
        self.assertIn(f"Заявка номер #A{application_id}", search_html)
        self.assertIn(f'value="#A{application_id}"', search_html)

    def test_user_can_cancel_application(self):
        with self.app.app_context():
            user = User(username="client", password_hash="test", role="user")
            db.session.add(user)
            db.session.flush()
            property_item = Property.query.first()
            application = UserApplication(
                user_id=user.id,
                property_id=property_item.id,
                application_type="message",
                message="Заявка по объекту",
                status="Новая",
            )
            db.session.add(application)
            db.session.commit()
            user_id = user.id
            application_id = application.id

        with self.client.session_transaction() as session:
            session["user_id"] = user_id

        response = self.client.post(
            f"/account/applications/{application_id}/cancel",
            follow_redirects=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Тестовая заявка", response.get_data(as_text=True))
        with self.app.app_context():
            application = db.session.get(UserApplication, application_id)
            self.assertEqual(application.status, "Отменена")


    def test_phone_application_requires_valid_phone(self):
        with self.app.app_context():
            user = User(username="phone-client", password_hash="test", role="user")
            db.session.add(user)
            db.session.flush()
            property_item = Property.query.first()
            user_id = user.id
            property_id = property_item.id
            db.session.commit()

        with self.client.session_transaction() as session:
            session["user_id"] = user_id

        invalid_response = self.client.post(
            f"/application/{property_id}",
            data={"application_type": "phone", "name": "Р’РёРєС‚РѕСЂ", "phone": "abc"},
            follow_redirects=True,
        )

        self.assertEqual(invalid_response.status_code, 200)
        with self.app.app_context():
            self.assertEqual(UserApplication.query.filter_by(user_id=user_id).count(), 0)

        valid_response = self.client.post(
            f"/application/{property_id}",
            data={"application_type": "phone", "name": "Р’РёРєС‚РѕСЂ", "phone": "+7 (900) 111-22-33"},
            follow_redirects=True,
        )

        self.assertEqual(valid_response.status_code, 200)
        with self.app.app_context():
            user = db.session.get(User, user_id)
            application = UserApplication.query.filter_by(user_id=user_id).one()
            self.assertEqual(user.phone, "+7 (900) 111-22-33")
            self.assertEqual(application.application_type, "phone")

    def test_long_names_are_rejected(self):
        with self.app.app_context():
            user = User(username="long-name-client", password_hash="test", role="user")
            db.session.add(user)
            db.session.flush()
            property_item = Property.query.first()
            user_id = user.id
            property_id = property_item.id
            db.session.commit()

        with self.client.session_transaction() as session:
            session["user_id"] = user_id

        long_name = "Р’" * 40
        settings_response = self.client.post(
            "/account/settings",
            data={"display_name": long_name, "phone": ""},
            follow_redirects=True,
        )
        application_response = self.client.post(
            f"/application/{property_id}",
            data={"application_type": "phone", "name": long_name, "phone": "+7 (900) 111-22-33"},
            follow_redirects=True,
        )

        self.assertEqual(settings_response.status_code, 200)
        self.assertEqual(application_response.status_code, 200)
        with self.app.app_context():
            user = db.session.get(User, user_id)
            self.assertIsNone(user.display_name)
            self.assertEqual(UserApplication.query.filter_by(user_id=user_id).count(), 0)


if __name__ == "__main__":
    unittest.main()
