from backend.app.export.domain.people import replace_subjects

EMAILS = {"sub-1": "ana@example.test"}


def test_a_known_subject_in_json_becomes_the_email_at_any_depth():
    value = {"user_id": "sub-1", "nested": [{"by": "sub-1"}, "sub-1", 3], "other": "keep"}

    assert replace_subjects(value, EMAILS) == {
        "user_id": "ana@example.test",
        "nested": [{"by": "ana@example.test"}, "ana@example.test", 3],
        "other": "keep",
    }


def test_text_that_only_contains_a_subject_is_not_touched():
    assert replace_subjects({"note": "asked sub-1 to review"}, EMAILS) == {
        "note": "asked sub-1 to review"
    }


def test_scalars_and_none_pass_through():
    assert [replace_subjects(v, EMAILS) for v in (None, 1, True, "x")] == [None, 1, True, "x"]


def test_the_original_is_not_modified():
    value = {"user_id": "sub-1"}

    replace_subjects(value, EMAILS)

    assert value == {"user_id": "sub-1"}
