"""تست‌های کپی گروه مراحل با نام جدید و شماره سطح درخت (نسخه ۱٫۱۷٫۱).

سناریو: گروه درختی نمونه (دو ریشه + گره دوفرزندی) کپی می‌شود؛ ساختار، ترتیب و سطح گره‌ها
عیناً تکرار و گروه کپی مستقل از اصلی ویرایش می‌شود؛ نام خودکار «(کپی)» و «(کپی ۲)»؛
نام تکراری رد می‌شود؛ کپیِ گروهِ در حال استفاده در درخواست‌ها مجاز است؛ فیلد level
در خروجی گروه‌ها و جزئیات درخواست، ریشه را سطح ۱ و هر فرزند را یک سطح پایین‌تر می‌دهد.
"""
import os
import tempfile
import unittest

# متغیرهای محیطی باید پیش از هر import از اپ تنظیم شوند تا موتور دیتابیس روی فایل موقت بنشیند
_TMP = tempfile.mkdtemp(prefix="parsflow-test-copy-")
os.environ["WPARSA_DB"] = f"sqlite:///{_TMP}/test.db"
os.environ["WPARSA_UPLOADS"] = os.path.join(_TMP, "uploads")
os.environ["WPARSA_BACKUPS"] = os.path.join(_TMP, "backups")
os.environ["WPARSA_AUTOBACKUP"] = os.path.join(_TMP, "autobackup")

from fastapi.testclient import TestClient  # noqa: E402

from app.auth import hash_password  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Role, User  # noqa: E402

# گروه درختی تست: ریشه‌های sales و warehouse؛ فرزندان sales: technical و finance
TREE_NODES = [
    {"key": "sales", "parent": None},
    {"key": "warehouse", "parent": None},
    {"key": "technical", "parent": "sales"},
    {"key": "finance", "parent": "sales"},
]


class StageGroupCopyTest(unittest.TestCase):
    """تست اندپوینت کپی گروه مراحل و فیلد level در خروجی‌های درختی"""

    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            if db.query(User).count() == 0:
                db.add(User(username="manager", password_hash=hash_password("WparsA"), full_name="مدیر", role=Role.manager, sections=[]))
                db.add(User(username="sales", password_hash=hash_password("123456"), full_name="فروش", role=Role.user, sections=["sales"]))
                db.add(User(username="requester", password_hash=hash_password("123456"), full_name="ثبت", role=Role.user, sections=["initial"]))
                db.commit()
        finally:
            db.close()
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        engine.dispose()

    # ---------- ابزارهای کمکی ----------

    def _login(self, username, password="123456"):
        res = self.client.post("/api/auth/login", data={"username": username, "password": password})
        self.assertEqual(res.status_code, 200, res.text)
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    _SEQ = [0]

    def _create_tree_group(self, headers, name=None):
        StageGroupCopyTest._SEQ[0] += 1
        name = name or f"گروه تست درختی {StageGroupCopyTest._SEQ[0]}"
        res = self.client.post("/api/stage-groups", json={"name": name, "tree": TREE_NODES}, headers=headers)
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()

    # ---------- کپی ساختار و استقلال گروه کپی ----------

    def test_copy_creates_independent_group_with_same_structure_and_levels(self):
        h = self._login("manager", "WparsA")
        src = self._create_tree_group(h)
        res = self.client.post(f"/api/stage-groups/{src['id']}/copy", json={"name": "کپی ساختاریافته"}, headers=h)
        self.assertEqual(res.status_code, 201, res.text)
        copy = res.json()
        self.assertEqual(copy["name"], "کپی ساختاریافته")
        self.assertFalse(copy["is_default"])
        self.assertNotEqual(copy["id"], src["id"])
        # ساختار و ترتیب (DFS) و سطح گره‌ها عیناً مثل اصلی — ریشه‌ها سطح ۱ و فرزندان فروش سطح ۲
        self.assertEqual(copy["sections"], src["sections"])
        self.assertEqual(copy["tree"], src["tree"])
        self.assertEqual([n["level"] for n in copy["tree"]], [1, 2, 2, 1])
        self.assertEqual([n["parent"] for n in copy["tree"]], [None, "sales", "sales", None])
        # استقلال: تغییر ساختار کپی نباید اصلی را دست‌خوش کند
        new_tree = [
            {"key": "sales", "parent": None},
            {"key": "technical", "parent": "sales"},
            {"key": "finance", "parent": None},
            {"key": "warehouse", "parent": "finance"},
        ]
        res = self.client.patch(f"/api/stage-groups/{copy['id']}", json={"name": "کپی ساختاریافته", "tree": new_tree}, headers=h)
        self.assertEqual(res.status_code, 200, res.text)
        groups = self.client.get("/api/stage-groups", headers=h).json()
        by_id = {g["id"]: g for g in groups}
        # گروه اصلی دست‌نخورده — همان ساختار DFS اولیه با ریشه‌های بدون والد
        self.assertEqual([n["key"] for n in by_id[src["id"]]["tree"]], ["sales", "technical", "finance", "warehouse"])
        self.assertEqual([n["parent"] for n in by_id[src["id"]]["tree"]], [None, "sales", "sales", None])
        self.assertEqual(by_id[copy["id"]]["tree"][3]["parent"], "finance")

    def test_copy_auto_name_and_persian_counter(self):
        h = self._login("manager", "WparsA")
        src = self._create_tree_group(h)
        # بدون نام → «{نام اصلی} (کپی)»
        res = self.client.post(f"/api/stage-groups/{src['id']}/copy", json={}, headers=h)
        self.assertEqual(res.status_code, 201, res.text)
        self.assertEqual(res.json()["name"], f"{src['name']} (کپی)")
        # کپی دوم بدون نام → شمارنده فارسی «(کپی ۲)»
        res = self.client.post(f"/api/stage-groups/{src['id']}/copy", headers=h)
        self.assertEqual(res.status_code, 201, res.text)
        self.assertEqual(res.json()["name"], f"{src['name']} (کپی ۲)")

    def test_copy_duplicate_explicit_name_is_rejected(self):
        h = self._login("manager", "WparsA")
        src = self._create_tree_group(h)
        res = self.client.post(f"/api/stage-groups/{src['id']}/copy", json={"name": src["name"]}, headers=h)
        self.assertEqual(res.status_code, 400, res.text)
        self.assertIn("از قبل وجود دارد", res.json()["detail"])

    def test_copy_requires_manager(self):
        h = self._login("manager", "WparsA")
        src = self._create_tree_group(h)
        res = self.client.post(f"/api/stage-groups/{src['id']}/copy", json={"name": "کپی از دست کاربر عادی"}, headers=self._login("sales"))
        self.assertEqual(res.status_code, 403, res.text)
        self.assertIn("ادمین", res.json()["detail"])

    def test_copy_of_group_in_use_is_allowed_and_original_untouched(self):
        h = self._login("manager", "WparsA")
        src = self._create_tree_group(h)
        res = self.client.post(
            "/api/requests",
            data={"title": "درخواست تست گروه در حال استفاده", "org_name": "سازمان تست", "description": "تست کپی گروه در حال استفاده", "priority": "normal", "stage_group_id": str(src["id"])},
            headers=self._login("requester"),
        )
        self.assertEqual(res.status_code, 201, res.text)
        rid = res.json()["id"]
        # گروه در حال استفاده کپی می‌شود (برخلاف حذف که ممنوع است)
        res = self.client.post(f"/api/stage-groups/{src['id']}/copy", json={"name": "نسخه دوم فرآیند"}, headers=h)
        self.assertEqual(res.status_code, 201, res.text)
        # گروه اصلی همچنان متصل به درخواست است و جزئیات درخواست سطح‌ها را می‌دهد
        detail = self.client.get(f"/api/requests/{rid}", headers=self._login("manager", "WparsA")).json()
        self.assertEqual(detail["stage_group_id"], src["id"])
        self.assertEqual([(n["key"], n["level"]) for n in detail["stage_group_tree"]], [("sales", 1), ("technical", 2), ("finance", 2), ("warehouse", 1)])

    def test_level_numbers_linear_and_tree_output(self):
        h = self._login("manager", "WparsA")
        StageGroupCopyTest._SEQ[0] += 1
        linear_name = f"گروه خطی تست {StageGroupCopyTest._SEQ[0]}"
        res = self.client.post("/api/stage-groups", json={"name": linear_name, "sections": ["sales", "warehouse", "finance"]}, headers=h)
        self.assertEqual(res.status_code, 201, res.text)
        linear = res.json()
        # جریان خطی: هر مرحله فرزند مرحله قبل — سطح‌ها ۱، ۲، ۳
        self.assertEqual([(n["key"], n["level"], n["parent"]) for n in linear["tree"]], [("sales", 1, None), ("warehouse", 2, "sales"), ("finance", 3, "warehouse")])
        # درخت دوفرزندی به‌ترتیب DFS: ریشه فروش سطح ۱، فرزندانش فنی/مالی سطح ۲ و ریشه انبار سطح ۱
        tree_grp = self._create_tree_group(h)
        self.assertEqual([(n["key"], n["level"]) for n in tree_grp["tree"]], [("sales", 1), ("technical", 2), ("finance", 2), ("warehouse", 1)])


if __name__ == "__main__":
    unittest.main()
