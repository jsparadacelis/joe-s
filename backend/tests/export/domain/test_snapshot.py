from backend.app.export.domain.snapshot import EntityRows, StudySnapshot


def test_the_counts_are_the_rows_of_each_entity_in_order():
    snapshot = StudySnapshot(
        study_id="s",
        entities=(
            EntityRows("studies", ("id",), (("a",),)),
            EntityRows("projects", ("id",), (("a",), ("b",), ("c",))),
            EntityRows("risks", ("id",), ()),
        ),
    )

    assert snapshot.counts() == {"studies": 1, "projects": 3, "risks": 0}
    assert list(snapshot.counts()) == ["studies", "projects", "risks"]


def test_a_row_is_read_by_column_name():
    entity = EntityRows("projects", ("id", "code"), (("a", "PRY-1"),))

    assert entity.records() == [{"id": "a", "code": "PRY-1"}]
