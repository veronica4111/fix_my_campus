"""Repository contract tests with a small SQL-aware fake MySQL connection."""
from datetime import datetime
import copy
import io
import os
import re
import unittest
from unittest.mock import Mock, patch
from werkzeug.datastructures import FileStorage

from app import create_app
from app.repository import DemoRepository, MySQLRepository, RepositoryError, get_repository


class FakeStore:
    def __init__(self):
        self.categories = [{"id": 1, "name": "Other"}, {"id": 2, "name": "Electricity"}]
        self.reports = {}
        self.updates = []
        self.statements = []
        self.next_report_id = 1
        self.next_update_id = 1
        self.last_params = None
        self.fail_history_insert = False
        self.fail_report_insert = False
        self.events = []
        self.commits = 0
        self.rollbacks = 0

    def connect(self):
        return FakeConnection(self)


class FakeConnection:
    def __init__(self, store):
        self.store = store
        self.snapshot = (copy.deepcopy(store.reports), copy.deepcopy(store.updates),
                         store.next_report_id, store.next_update_id)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def cursor(self):
        return FakeCursor(self.store)

    def commit(self):
        self.store.commits += 1

    def rollback(self):
        (self.store.reports, self.store.updates,
         self.store.next_report_id, self.store.next_update_id) = self.snapshot
        self.store.rollbacks += 1


class FakeCursor:
    def __init__(self, store):
        self.store = store
        self.lastrowid = None
        self.result = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, sql, params=()):
        self.store.last_params = params
        self.store.statements.append((sql, params))
        if sql.startswith("SELECT id, name FROM categories"):
            self.result = sorted(self.store.categories, key=lambda category: category["name"])
        elif sql.startswith("SELECT id FROM categories WHERE name"):
            self.result = next((c for c in self.store.categories if c["name"] == params[0]), None)
        elif sql.startswith("INSERT INTO reports"):
            self.store.events.append("insert")
            if self.store.fail_report_insert:
                self.store.fail_report_insert = False
                raise RuntimeError("simulated report insert failure")
            self.lastrowid = self.store.next_report_id
            self.store.next_report_id += 1
            self.store.reports[self.lastrowid] = {
                "id": self.lastrowid, "tracking_code": params[0], "title": params[1],
                "description": params[2], "category_id": params[3],
                "category": next(c["name"] for c in self.store.categories if c["id"] == params[3]),
                "building": params[4], "room": params[5], "status": params[6],
                "image_key": params[7], "created_at": datetime(2026, 1, 1),
                "updated_at": datetime(2026, 1, 1), "resolved_at": None,
            }
            self.result = None
        elif sql.startswith("INSERT INTO report_updates"):
            if self.store.fail_history_insert:
                self.store.fail_history_insert = False
                raise RuntimeError("simulated history insert failure")
            self.store.updates.append({"id": self.store.next_update_id, "report_id": params[0],
                                       "status": params[1], "admin_comment": params[2],
                                       "created_at": datetime(2026, 1, self.store.next_update_id)})
            self.store.next_update_id += 1
            self.result = None
        elif "FROM reports r JOIN categories" in sql:
            report = None
            if "WHERE r.tracking_code" in sql:
                report = next((r for r in self.store.reports.values() if r["tracking_code"] == params[0]), None)
            elif "WHERE r.id" in sql:
                report = self.store.reports.get(params[0])
            if report:
                latest = next((u["admin_comment"] for u in reversed(self.store.updates)
                               if u["report_id"] == report["id"] and u["admin_comment"]), None)
                self.result = dict(report, admin_update=latest)
            else:
                self.result = None
        elif sql.startswith("SELECT id FROM reports WHERE id"):
            self.result = {"id": params[0]} if params[0] in self.store.reports else None
        elif sql.startswith("UPDATE reports SET status"):
            report = self.store.reports.get(params[2])
            if report:
                report["status"] = params[0]
                report["resolved_at"] = (report["resolved_at"] or datetime(2026, 12, 1)
                                          if params[1] == "Resolved" else None)
        elif sql.startswith("SELECT status, admin_comment, created_at FROM report_updates"):
            self.result = list(reversed([u for u in self.store.updates if u["report_id"] == params[0]]))
        else:
            raise AssertionError(f"Unexpected SQL: {sql}")

    def fetchone(self):
        return self.result

    def fetchall(self):
        return self.result


class MySQLRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.store = FakeStore()
        self.connection_patch = patch("app.repository.connect", side_effect=self.store.connect)
        self.connection_patch.start()
        self.addCleanup(self.connection_patch.stop)
        self.repository = MySQLRepository()

    def create_report(self):
        return self.repository.create_report({
            "title": "Broken light", "description": "A light is not working.",
            "category": "Other", "building": "North", "room": "12",
        })

    def image(self, mimetype="image/jpeg", name="client-name.jpg"):
        return FileStorage(stream=io.BytesIO(b"photo-data"), filename=name, content_type=mimetype)

    def test_category_retrieval(self):
        self.assertEqual([c["name"] for c in self.repository.get_categories()], ["Electricity", "Other"])

    def test_report_creation_generates_tracking_code_and_initial_history(self):
        report = self.create_report()
        self.assertEqual(report["status"], "Pending")
        self.assertRegex(report["tracking_code"], re.compile(r"^[A-Za-z0-9_-]{20,32}$"))
        self.assertEqual(len(self.store.updates), 1)
        self.assertEqual(self.store.updates[0]["status"], "Pending")

    def test_tracking_code_lookup_and_missing_reports(self):
        report = self.create_report()
        self.assertEqual(self.repository.get_report_by_tracking_code(report["tracking_code"])["id"], report["id"])
        self.assertIsNone(self.repository.get_report_by_tracking_code("unknown-tracking-code"))
        self.assertIsNone(self.repository.get_report(9876))

    def test_status_history_is_appended_and_latest_comment_is_returned(self):
        report = self.create_report()
        self.repository.update_status(report["id"], "In Progress", "Technician assigned")
        self.repository.update_status(report["id"], "Resolved", "Fixed")
        history = self.repository.list_status_updates(report["id"])
        self.assertEqual([item["status"] for item in history], ["Resolved", "In Progress", "Pending"])
        self.assertEqual(self.repository.get_report(report["id"])["admin_update"], "Fixed")
        self.assertIsNone(self.repository.list_status_updates(9876))

    def test_values_are_passed_as_sql_parameters(self):
        payload = {"title": "T'); DROP TABLE reports; --", "description": "A light is not working.",
                   "category": "Other", "building": "North", "room": "12"}
        self.repository.create_report(payload)
        insert_sql, insert_params = next((sql, params) for sql, params in self.store.statements
                                         if sql.startswith("INSERT INTO reports"))
        self.assertIn("%s", insert_sql)
        self.assertIn(payload["title"], insert_params)

    def test_create_rolls_back_if_initial_history_insert_fails(self):
        self.store.fail_history_insert = True
        with self.assertRaises(RepositoryError):
            self.create_report()
        self.assertEqual(self.store.reports, {})
        self.assertEqual(self.store.updates, [])
        self.assertEqual(self.store.rollbacks, 1)
        self.assertEqual(self.store.commits, 0)

    def test_configured_s3_upload_precedes_insert_and_stores_key(self):
        image_key = "reports/" + "a" * 32 + ".jpg"

        def upload(_image):
            self.store.events.append("upload")
            return image_key

        with patch("app.repository.storage.is_configured", return_value=True), \
             patch("app.repository.storage.upload_report_image", side_effect=upload):
            report = self.repository.create_report({
                "title": "Broken light", "description": "A light is not working.",
                "category": "Other", "building": "North", "room": "12",
            }, self.image())
        self.assertEqual(self.store.events, ["upload", "insert"])
        self.assertEqual(report["image_key"], image_key)

    def test_s3_failure_still_saves_report_without_image(self):
        with patch("app.repository.storage.is_configured", return_value=True), \
             patch("app.repository.storage.upload_report_image", side_effect=RuntimeError("offline")):
            report = self.repository.create_report({
                "title": "Broken light", "description": "A light is not working.",
                "category": "Other", "building": "North", "room": "12",
            }, self.image())
        self.assertIsNone(report["image_key"])
        self.assertEqual(self.store.commits, 1)

    def test_database_failure_after_upload_deletes_uploaded_object(self):
        self.store.fail_report_insert = True
        image_key = "reports/" + "b" * 32 + ".png"
        with patch("app.repository.storage.is_configured", return_value=True), \
             patch("app.repository.storage.upload_report_image", return_value=image_key), \
             patch("app.repository.storage.delete_object") as delete_object:
            with self.assertRaises(RepositoryError):
                self.repository.create_report({
                    "title": "Broken light", "description": "A light is not working.",
                    "category": "Other", "building": "North", "room": "12",
                }, self.image("image/png"))
        delete_object.assert_called_once_with(image_key)
        self.assertEqual(self.store.rollbacks, 1)

    def test_s3_unconfigured_keeps_report_creation_without_upload(self):
        with patch("app.repository.storage.is_configured", return_value=False), \
             patch("app.repository.storage.upload_report_image") as upload:
            report = self.repository.create_report({
                "title": "Broken light", "description": "A light is not working.",
                "category": "Other", "building": "North", "room": "12",
            }, self.image())
        upload.assert_not_called()
        self.assertIsNone(report["image_key"])

    def test_upload_failure_flash_is_shown_when_report_saved(self):
        env = {"APP_ENV": "production", "MYSQL_DATABASE": "campus", "MYSQL_HOST": "db",
               "MYSQL_USER": "app", "MYSQL_PASSWORD": "secret", "SECRET_KEY": "test"}
        with patch.dict(os.environ, env, clear=True):
            app = create_app()
            app.extensions["repository"] = self.repository
            with patch("app.routes.storage.is_configured", return_value=True), \
                 patch("app.repository.storage.is_configured", return_value=True), \
                 patch("app.repository.storage.upload_report_image", side_effect=RuntimeError("offline")):
                response = app.test_client().post("/reports/new", data={
                    "title": "Broken light", "description": "A light is not working.",
                    "category": "Other", "building": "North", "room": "12",
                    "image": (io.BytesIO(b"photo"), "photo.jpg", "image/jpeg"),
                }, content_type="multipart/form-data", follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"photo was not stored", response.data)

    def test_presigned_url_is_only_generated_for_report_with_image_key(self):
        class ReportRepo:
            is_demo = False

            def __init__(self, image_key):
                self.image_key = image_key

            def get_report_by_tracking_code(self, _code):
                return {"id": 1, "tracking_code": "code", "title": "Broken light",
                        "description": "A light is not working.", "category": "Other",
                        "building": "North", "room": "12", "status": "Pending",
                        "admin_update": None, "image_key": self.image_key, "image_url": None,
                        "created_at": datetime(2026, 1, 1), "updated_at": datetime(2026, 1, 1)}

        app = create_app()
        app.extensions["repository"] = ReportRepo(None)
        with patch("app.routes.storage.is_configured", return_value=True), \
             patch("app.routes.storage.presigned_url", return_value="https://signed.example/photo") as signed:
            without_photo = app.test_client().get("/reports/code")
            self.assertNotIn(b"signed.example", without_photo.data)
            signed.assert_not_called()
            app.extensions["repository"] = ReportRepo("reports/example.jpg")
            with_photo = app.test_client().get("/reports/code")
        self.assertIn(b"https://signed.example/photo", with_photo.data)
        signed.assert_called_once_with("reports/example.jpg", expires=300)

    def test_status_update_rolls_back_if_history_insert_fails(self):
        report = self.create_report()
        initial_history = list(self.store.updates)
        self.store.fail_history_insert = True
        with self.assertRaises(RepositoryError):
            self.repository.update_status(report["id"], "Resolved", "Fixed")
        self.assertEqual(self.store.reports[report["id"]]["status"], "Pending")
        self.assertIsNone(self.store.reports[report["id"]]["resolved_at"])
        self.assertEqual(self.store.updates, initial_history)

    def test_resolved_at_is_set_on_resolution_and_cleared_when_reopened(self):
        report = self.create_report()
        resolved = self.repository.update_status(report["id"], "Resolved", "Fixed")
        self.assertEqual(resolved["resolved_at"], datetime(2026, 12, 1))
        reopened = self.repository.update_status(report["id"], "In Progress", "Reopened")
        self.assertIsNone(reopened["resolved_at"])


class StorageTests(unittest.TestCase):
    def test_upload_key_extension_mapping_and_content_type(self):
        client = Mock()
        for mimetype, extension in (("image/jpeg", "jpg"), ("image/png", "png"),
                                    ("image/webp", "webp")):
            image = FileStorage(stream=io.BytesIO(b"photo-data"), filename="ignored.txt",
                                content_type=mimetype)
            image.stream.read()
            with self.subTest(mimetype=mimetype), \
                 patch("app.storage._client", return_value=client), \
                 patch.dict(os.environ, {"S3_BUCKET": "private-bucket"}):
                from app.storage import upload_report_image
                key = upload_report_image(image)
            self.assertRegex(key, rf"^reports/[0-9a-f]{{32}}\.{extension}$")
            self.assertEqual(client.put_object.call_args.kwargs["ContentType"], mimetype)
            self.assertEqual(client.put_object.call_args.kwargs["Bucket"], "private-bucket")
            client.reset_mock()

class ApplicationConfigurationTests(unittest.TestCase):
    def test_production_requires_mysql_configuration(self):
        with patch.dict(os.environ, {"APP_ENV": "production"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "MYSQL_DATABASE is required"):
                get_repository()

    def test_database_failure_does_not_fall_back_to_demo(self):
        env = {"APP_ENV": "production", "MYSQL_DATABASE": "campus", "MYSQL_HOST": "db",
               "MYSQL_USER": "app", "MYSQL_PASSWORD": "secret"}
        with patch.dict(os.environ, env, clear=True):
            repository = get_repository()
            self.assertIsInstance(repository, MySQLRepository)
            with patch("app.repository.connect", side_effect=ConnectionError("offline")):
                with self.assertRaises(RepositoryError):
                    repository.get_categories()
            self.assertNotIsInstance(repository, DemoRepository)

    def test_category_failure_renders_service_unavailable_page(self):
        env = {"APP_ENV": "production", "MYSQL_DATABASE": "campus", "MYSQL_HOST": "db",
               "MYSQL_USER": "app", "MYSQL_PASSWORD": "secret", "SECRET_KEY": "test"}
        with patch.dict(os.environ, env, clear=True):
            app = create_app()
            with patch("app.repository.connect", side_effect=ConnectionError("offline")):
                response = app.test_client().get("/reports/new")
        self.assertEqual(response.status_code, 503)
        self.assertIn(b"Categories are temporarily unavailable", response.data)


if __name__ == "__main__":
    unittest.main()
