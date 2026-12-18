"""تست‌های جریان درختی و شاخه‌های موازی چرخه کار (نسخه ۱٫۱۷).

سناریو: گروه درختی با دو ریشه (فروش، انبار) که فرزندان‌شان فنی و مالی‌اند؛
ارسال مجزا و همزمان به دو ریشه، پیشرفت مستقل شاخه‌ها، تکمیل یک شاخه، رد شاخه دیگر،
رفتن به تائید نهایی و تکمیل چرخه — به‌همراه مهاجرت زنجیره‌ای گروه‌های خطی قدیمی.
"""
import os
import tempfile
import unittest

# متغیرهای محیطی باید پیش از هر import از اپ تنظیم شوند تا موتور دیتابیس روی فایل موقت بنشیند
_TMP = tempfile.mkdtemp(prefix="parsflow-test-")
os.environ["WPARSA_DB"] = f"sqlite:///{_TMP}/test.db"
os.environ["WPARSA_UPLOADS"] = os.path.join(_TMP, "uploads")
os.environ["WPARSA_BACKUPS"] = os.path.join(_TMP, "backups")
os.environ["WPARSA_AUTOBACKUP"] = os.path.join(_TMP, "autobackup")

from fastapi.testclient import TestClient  # noqa: E402

from app.auth import hash_password  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import _backfill_group_tree, app  # noqa: E402
from app.models import Role, StageGroup, StageGroupItem, User  # noqa: E402


class TreeWorkflowTest(unittest.TestCase):
    """تست انتها-به-انتهای انشعاب درختی روی اپ واقعی با دیتابیس موقت"""

    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            if db.query(User).count() == 0:
                db.add(User(username="manager", password_hash=hash_password("WparsA"), full_name="مدیر", role=Role.manager, sections=[]))
                db.add(User(username="sales", password_hash=hash_password("123456"), full_name="فروش", role=Role.user, sections=["sales"]))
                db.add(User(username="warehouse", password_hash=hash_password("123456"), full_name="انبار", role=Role.user, sections=["warehouse"]))
                db.add(User(username="technical", password_hash=hash_password("123456"), full_name="فنی", role=Role.user, sections=["technical"]))
                db.add(User(username="finance", password_hash=hash_password("123456"), full_name="مالی", role=Role.user, sections=["finance"]))
                db.add(User(username="requester", password_hash=hash_password("123456"), full_name="ثبت", role=Role.user, sections=["initial"]))
                db.commit()
        finally:
            db.close()
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        engine.dispose()

    # ---------- ابزارهای کمکی ----------

    def _login(self, username, password):
        res = self.client.post("/api/auth/login", data={"username": username, "password": password})
        self.assertEqual(res.status_code, 200, res.text)
        return {"Authorization": f"Bearer {res.json()['access_token']}"}

    _GROUP_SEQ = [0]

    def _create_tree_group(self, headers):
        TreeWorkflowTest._GROUP_SEQ[0] += 1
        name = f"گروه درختی تست {TreeWorkflowTest._GROUP_SEQ[0]}"
        res = self.client.post(
            "/api/stage-groups",
            headers=headers,
            json={
                "name": name,
                "tree": [
                    {"key": "sales", "parent": None},
                    {"key": "warehouse", "parent": None},
                    {"key": "technical", "parent": "sales"},
                    {"key": "finance", "parent": "warehouse"},
                ],
            },
        )
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()

    def _create_request(self, headers, group_id, title="درخواست درختی"):
        res = self.client.post(
            "/api/requests",
            headers=headers,
            data={"title": title, "org_name": "شرکت تست", "stage_group_id": str(group_id)},
        )
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()["id"]

    def _detail(self, headers, rid):
        res = self.client.get(f"/api/requests/{rid}", headers=headers)
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    def _post(self, headers, path, json=None):
        res = self.client.post(f"/api/requests/{path}", headers=headers, json=json)
        return res

    # ---------- تست‌ها ----------

    def test_fork_and_parallel_branches_full_cycle(self):
        """انشعاب همزمان به دو ریشه، پیشرفت مستقل، تکمیل یک شاخه، رد شاخه دیگر → تائید نهایی"""
        m = self._login("manager", "WparsA")
        grp = self._create_tree_group(m)
        # خروجی tree گروه — والد و شماره سطح هر گره باید درست باشد (ریشه = سطح ۱)
        self.assertEqual(grp["tree"], [
            {"key": "sales", "parent": None, "level": 1},
            {"key": "technical", "parent": "sales", "level": 2},
            {"key": "warehouse", "parent": None, "level": 1},
            {"key": "finance", "parent": "warehouse", "level": 2},
        ])
        rid = self._create_request(m, grp["id"])

        # ارسال مجزا و همزمان به فروش و انبار — دو شاخه موازی
        res = self._post(m, f"{rid}/submit", {"note": "ارسال به هر دو", "to_stages": ["sales", "warehouse"]})
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        active = [b["stage_key"] for b in body["branches"] if b["is_active"]]
        self.assertEqual(sorted(active), ["sales", "warehouse"])

        # هر شاخه مستقل جلو می‌رود: فروش → فنی و انبار → مالی
        self.assertEqual(self._post(m, f"{rid}/sales", {"approve": True, "note": "ok"}).json()["status"], "technical")
        self.assertEqual(self._post(m, f"{rid}/warehouse", {"approve": True, "note": "ok"}).json()["status"], "finance")
        body = self._detail(m, rid)
        self.assertEqual(sorted(b["stage_key"] for b in body["branches"] if b["is_active"]), sorted(["technical", "finance"]))

        # فنی (برگ درخت) تایید می‌شود — شاخه done و چرخه روی مالی ادامه دارد
        res = self._post(m, f"{rid}/technical", {"approve": True, "note": "ok"})
        self.assertEqual(res.json()["status"], "finance")
        body = self._detail(m, rid)
        by_key = {b["stage_key"]: b for b in body["branches"]}
        self.assertTrue(by_key["technical"]["is_done"])
        self.assertFalse(by_key["technical"]["is_active"])
        self.assertTrue(by_key["finance"]["is_active"])

        # انشعاب از مرحله برگ به غیرفرزند ممنوع است
        res = self._post(m, f"{rid}/technical", {"approve": True, "note": "x", "to_stages": ["finance"]})
        self.assertEqual(res.status_code, 400)

        # رد مالی — آخرین شاخه رد می‌شود اما شاخه done داریم → درخواست به تائید نهایی می‌رود
        res = self._post(m, f"{rid}/finance", {"approve": False, "note": "رد مالی"})
        self.assertEqual(res.json()["status"], "final_approval")

        # تائید نهایی → چرخه کامل
        res = self._post(m, f"{rid}/final", {"approve": True, "note": "پایان"})
        self.assertEqual(res.json()["status"], "completed")

    def test_multi_child_without_selection_is_rejected(self):
        """گره چندفرزندی بدون انتخاب مقصد قبول نمی‌شود — پیام فارسی با کد ۴۰۰"""
        m = self._login("manager", "WparsA")
        grp = self._create_tree_group(m)
        rid = self._create_request(m, grp["id"], "انتخاب مقصد الزامی")
        res = self._post(m, f"{rid}/submit", {"note": "بدون انتخاب"})
        self.assertEqual(res.status_code, 400)
        self.assertIn("چند مرحله بعدی", res.json()["detail"])

    def test_single_child_default_and_linear_regression(self):
        """جریان خطی پیش‌فرض بدون انشعاب مثل قبل کار می‌کند — پیش‌فرض تک‌فرزندِ گره"""
        m = self._login("manager", "WparsA")
        # گروه خطی با ورودی sections — زنجیره‌ای تعبیر می‌شود
        res = self.client.post(
            "/api/stage-groups",
            headers=m,
            json={"name": "گروه خطی تست", "sections": ["sales", "technical"]},
        )
        self.assertEqual(res.status_code, 201, res.text)
        grp = res.json()
        self.assertEqual(grp["tree"], [{"key": "sales", "parent": None, "level": 1}, {"key": "technical", "parent": "sales", "level": 2}])
        rid = self._create_request(m, grp["id"], "جریان خطی")
        # پیش‌فرض ارسال → فروش؛ تایید فروش → فنی؛ تایید فنی (برگ) → تائید نهایی
        self.assertEqual(self._post(m, f"{rid}/submit", {"note": "ارسال"}).json()["status"], "sales")
        self.assertEqual(self._post(m, f"{rid}/sales", {"approve": True, "note": "ok"}).json()["status"], "technical")
        res = self._post(m, f"{rid}/technical", {"approve": True, "note": "ok"})
        self.assertEqual(res.json()["status"], "final_approval")
        self.assertEqual(self._post(m, f"{rid}/final", {"approve": True, "note": "پایان"}).json()["status"], "completed")

    def test_branch_reject_with_active_sibling_keeps_flow(self):
        """رد یک شاخه وقتی شاخه فعال دیگر وجود دارد — چرخه روی شاخه دیگر ادامه می‌یابد"""
        m = self._login("manager", "WparsA")
        grp = self._create_tree_group(m)
        rid = self._create_request(m, grp["id"], "رد یک شاخه")
        self._post(m, f"{rid}/submit", {"note": "x", "to_stages": ["sales", "warehouse"]})
        res = self._post(m, f"{rid}/sales", {"approve": False, "note": "رد فروش"})
        self.assertEqual(res.json()["status"], "warehouse")
        body = self._detail(m, rid)
        by_key = {b["stage_key"]: b for b in body["branches"]}
        self.assertTrue(by_key["sales"]["is_rejected"])
        self.assertTrue(by_key["warehouse"]["is_active"])

    def test_legacy_linear_group_backfill_chains_items(self):
        """مهاجرت استارتاپ: گروه خطیِ فاقد والد به زنجیره پیوند داده می‌شود؛ گروه درختی دست‌نخورده می‌ماند"""
        db = SessionLocal()
        try:
            legacy = StageGroup(name="گروه قدیمی تست", created_by=None)
            db.add(legacy)
            db.flush()
            for pos, key in enumerate(["sales", "warehouse", "finance"]):
                db.add(StageGroupItem(group_id=legacy.id, stage_key=key, position=pos))
            star = StageGroup(name="گروه ستاره‌ای تست", created_by=None, has_custom_tree=True)
            db.add(star)
            db.flush()
            for pos, key in enumerate(["sales", "warehouse"]):
                db.add(StageGroupItem(group_id=star.id, stage_key=key, position=pos))
            db.commit()

            _backfill_group_tree()

            db.expire_all()
            items = {it.stage_key: it for it in db.query(StageGroupItem).filter(StageGroupItem.group_id == legacy.id)}
            self.assertIsNone(items["sales"].parent_id)
            self.assertEqual(items["warehouse"].parent_id, items["sales"].id)
            self.assertEqual(items["finance"].parent_id, items["warehouse"].id)
            star_items = db.query(StageGroupItem).filter(StageGroupItem.group_id == star.id).all()
            self.assertTrue(all(it.parent_id is None for it in star_items))
        finally:
            # پاکسازی تا تست‌های دیگر این گروه‌ها را نبینند
            db.query(StageGroupItem).filter(StageGroupItem.group_id.in_(
                [g.id for g in db.query(StageGroup).filter(StageGroup.name.in_(["گروه قدیمی تست", "گروه ستاره‌ای تست"]))]
            )).delete(synchronize_session=False)
            db.query(StageGroup).filter(StageGroup.name.in_(["گروه قدیمی تست", "گروه ستاره‌ای تست"])).delete(synchronize_session=False)
            db.commit()
            db.close()


if __name__ == "__main__":
    unittest.main()
