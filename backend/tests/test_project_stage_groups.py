import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.demo_data import PROJECT_SAMPLE_ROWS, seed_demo_project_requests
from app.models import (
    Role,
    StageGroup,
    StageGroupItem,
    StageLog,
    StageNote,
    StageUnit,
    Status,
    User,
    WorkRequest,
)
from app.project_stage_groups import (
    PROJECT_GROUP_NAMES,
    PROJECT_STAGE_NAMES,
    seed_project_stage_groups,
)


class ProjectStageGroupsTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_seeds_project_groups_with_ordered_units(self):
        created_units, created_groups = seed_project_stage_groups(self.db)
        self.db.commit()

        self.assertEqual((created_units, created_groups), (len(PROJECT_STAGE_NAMES), len(PROJECT_GROUP_NAMES)))
        units = {unit.name: unit for unit in self.db.query(StageUnit).all()}
        groups = {group.name: group for group in self.db.query(StageGroup).all()}
        self.assertEqual(set(groups), set(PROJECT_GROUP_NAMES))
        for name in PROJECT_GROUP_NAMES:
            self.assertEqual(
                groups[name].sections,
                [units[stage].key for stage in PROJECT_STAGE_NAMES],
            )

    def test_seed_is_idempotent_and_preserves_existing_group_edits(self):
        seed_project_stage_groups(self.db)
        self.db.commit()
        group = self.db.query(StageGroup).filter_by(name=PROJECT_GROUP_NAMES[0]).one()
        items = (
            self.db.query(StageGroupItem)
            .filter_by(group_id=group.id)
            .order_by(StageGroupItem.position)
            .all()
        )
        items[0].position = 1
        items[1].position = 0
        self.db.commit()

        created_units, created_groups = seed_project_stage_groups(self.db)
        self.db.commit()
        self.db.expire_all()

        self.assertEqual((created_units, created_groups), (0, 0))
        units = {unit.name: unit for unit in self.db.query(StageUnit).all()}
        expected_order = (
            PROJECT_STAGE_NAMES[1],
            PROJECT_STAGE_NAMES[0],
            *PROJECT_STAGE_NAMES[2:],
        )
        self.assertEqual(
            group.sections,
            [units[stage].key for stage in expected_order],
        )

    def test_creates_one_completed_full_cycle_request_per_project_group(self):
        self.db.add_all(
            [
                User(username="requester", password_hash="test", full_name="درخواست‌دهنده", role=Role.user),
                User(username="manager", password_hash="test", full_name="مدیر", role=Role.manager),
            ]
        )
        self.db.commit()
        seed_project_stage_groups(self.db)
        self.db.commit()

        self.assertEqual(seed_demo_project_requests(self.db), len(PROJECT_GROUP_NAMES))
        self.db.commit()
        requests = self.db.query(WorkRequest).order_by(WorkRequest.id).all()
        self.assertEqual(len(requests), len(PROJECT_GROUP_NAMES))
        for request in requests:
            self.assertEqual(request.status, Status.completed)
            self.assertEqual(len(request.stage_notes), len(PROJECT_STAGE_NAMES))
            self.assertEqual(len(request.logs), len(PROJECT_STAGE_NAMES) + 3)
            row_number, _, values = PROJECT_SAMPLE_ROWS[request.stage_group.name]
            self.assertEqual(
                [note.unit.name for note in request.stage_notes],
                list(PROJECT_STAGE_NAMES),
            )
            self.assertEqual(
                [note.body for note in request.stage_notes],
                [
                    f"ردیف {row_number} — {stage}: {value}"
                    for stage, value in zip(PROJECT_STAGE_NAMES, values)
                ],
            )
            self.assertEqual(
                {log.to_unit_id for log in request.logs if log.to_unit_id is not None},
                {note.stage_unit_id for note in request.stage_notes},
            )
            self.assertEqual(
                {log.from_unit_id for log in request.logs if log.from_unit_id is not None},
                {note.stage_unit_id for note in request.stage_notes},
            )

        self.assertEqual(seed_demo_project_requests(self.db), 0)


if __name__ == "__main__":
    unittest.main()
