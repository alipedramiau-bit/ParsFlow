import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import StageGroup, StageGroupItem, StageUnit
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


if __name__ == "__main__":
    unittest.main()
