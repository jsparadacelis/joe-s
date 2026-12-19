"""Contract of the documentary repositories: deliverables (RGB-36), the deliverable directory
and the change log (RGB-38), fakes in `fake_documents` against their Postgres adapters."""

from datetime import date, datetime, timezone

import pytest

from backend.app.changes.domain.change_request import ChangeRequest
from backend.app.changes.domain.errors import ProjectNotFound as ChangeProjectNotFound
from backend.app.changes.domain.status import ChangeStatus, DecisionMedium
from backend.app.changes.domain.status import Transition as ChangeTransition
from backend.app.deliverables.domain.deliverable import Deliverable
from backend.app.deliverables.domain.errors import ProjectNotFound as DeliverableProjectNotFound
from backend.app.deliverables.domain.status import DocumentStatus, Transition
from backend.tests.changes.application.support import DATA, LINK
from backend.tests.contracts.conftest import STUDY_A, STUDY_B, USER

CODE = "PRY-2026-001"
ISSUED_AT = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
UNKNOWN = "00000000-0000-0000-0000-000000000000"


def a_deliverable(project, name="Memoria (sample)"):
    return Deliverable.create(project_id=project, name=name, folder_link=LINK, phase=4, author=USER)


def issued(deliverable):
    for transition in (Transition.SUBMIT, Transition.APPROVE, Transition.ISSUE):
        deliverable = deliverable.transition(transition, actor="signer", at=ISSUED_AT)
    return deliverable


def a_change(project, origin=DATA["origin"]):
    return ChangeRequest.create(project_id=project, data={**DATA, "origin": origin})


class TestDeliverables:
    def test_gets_the_project_by_code_only_in_its_study(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)

        with backend.unit(STUDY_A) as repos:
            found = repos.deliverables.get_project(CODE)
            assert (found.id, found.code, found.current_phase) == (project, CODE, 4)
        with backend.unit(STUDY_B) as repos:
            assert repos.deliverables.get_project(CODE) is None

    def test_adds_with_a_new_id_and_lists_in_creation_order(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        other = backend.add_project(STUDY_A, "PRY-2026-002", phase=4)

        # One request per document: `created_at` is the time of its transaction.
        with backend.unit(STUDY_A) as repos:
            assert repos.deliverables.list(project) == []
            first = repos.deliverables.add(project, a_deliverable(project, "First (sample)"))
        with backend.unit(STUDY_A) as repos:
            second = repos.deliverables.add(project, a_deliverable(project, "Second (sample)"))
            repos.deliverables.add(other, a_deliverable(other))
        with backend.unit(STUDY_A) as repos:
            listed = repos.deliverables.list(project)
            assert repos.deliverables.get(project, first.id) == first
            assert repos.deliverables.get(other, first.id) is None
            assert repos.deliverables.get(project, UNKNOWN) is None
            assert repos.directory.deliverable_ids(project) == {first.id, second.id}

        assert first.id and first.id != second.id
        assert (first.project_id, first.status, first.version) == (project, DocumentStatus.DRAFT, 1)
        assert listed == [first, second]

    def test_saves_the_live_row_but_never_its_author(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        with backend.unit(STUDY_A) as repos:
            added = repos.deliverables.add(project, a_deliverable(project))

        changed = issued(added.edit(name="Renamed (sample)"))
        with backend.unit(STUDY_A) as repos:
            repos.deliverables.save(Deliverable(**{**changed.__dict__, "author": "someone-else"}))
        with backend.unit(STUDY_A) as repos:
            assert repos.deliverables.get(project, added.id) == changed

    def test_keeps_the_issued_versions_in_order_and_once(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        with backend.unit(STUDY_A) as repos:
            added = repos.deliverables.add(project, a_deliverable(project))
        first = issued(added)
        second = issued(first.transition(Transition.CORRECT, actor=USER, at=ISSUED_AT))

        with backend.unit(STUDY_A) as repos:
            assert repos.deliverables.versions(added.id) == []
            repos.deliverables.save_version(second)
            repos.deliverables.save_version(first)
        with pytest.raises(backend.refused):
            with backend.unit(STUDY_A) as repos:
                repos.deliverables.save_version(first)
        with backend.unit(STUDY_A) as repos:
            assert repos.deliverables.versions(added.id) == [first, second]

    def test_adding_to_a_project_of_another_study_is_project_not_found(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)

        with pytest.raises(DeliverableProjectNotFound):
            with backend.unit(STUDY_B) as repos:
                repos.deliverables.add(project, a_deliverable(project))

        with backend.unit(STUDY_A) as repos:
            assert repos.deliverables.list(project) == []

    def test_another_study_neither_reads_nor_writes_the_deliverables(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        with backend.unit(STUDY_A) as repos:
            added = repos.deliverables.add(project, a_deliverable(project))
            repos.deliverables.save_version(issued(added))

        with backend.unit(STUDY_B) as repos:
            assert repos.deliverables.list(project) == []
            assert repos.deliverables.get(project, added.id) is None
            assert repos.deliverables.versions(added.id) == []
            assert repos.directory.deliverable_ids(project) == frozenset()
            repos.deliverables.save(added.edit(name="Intruder (sample)"))
            corrected = issued(added).transition(Transition.CORRECT, actor=USER, at=ISSUED_AT)
            repos.deliverables.save_version(issued(corrected))

        with backend.unit(STUDY_A) as repos:
            assert repos.deliverables.get(project, added.id) == added
            assert [v.version for v in repos.deliverables.versions(added.id)] == [1]


class TestChangeRequests:
    def test_gets_the_project_by_code_only_in_its_study(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)

        with backend.unit(STUDY_A) as repos:
            found = repos.change_requests.get_project(CODE, lock=True)
            assert (found.id, found.code, found.current_phase) == (project, CODE, 4)
        with backend.unit(STUDY_B) as repos:
            assert repos.change_requests.get_project(CODE) is None

    def test_adds_with_a_new_id_and_lists_in_creation_order(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        other = backend.add_project(STUDY_A, "PRY-2026-002", phase=4)

        # One request per change: `created_at` is the time of its transaction.
        with backend.unit(STUDY_A) as repos:
            assert repos.change_requests.list(project) == []
            first = repos.change_requests.add(project, a_change(project, "First (sample)"))
        with backend.unit(STUDY_A) as repos:
            second = repos.change_requests.add(project, a_change(project, "Second (sample)"))
        with backend.unit(STUDY_A) as repos:
            listed = repos.change_requests.list(project)
            assert repos.change_requests.get(project, first.id) == first
            assert repos.change_requests.get(other, first.id) is None
            assert repos.change_requests.get(project, UNKNOWN) is None
            assert repos.change_requests.get(project, "change-request-1") is None

        assert first.id and first.id != second.id
        assert (first.status, first.version) == (ChangeStatus.PROPOSED, 1)
        assert listed == [first, second]

    def test_saves_every_field_of_the_change(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        with backend.unit(STUDY_A) as repos:
            added = repos.change_requests.add(project, a_change(project))

        decided = (
            added.edit(decision="Approved (sample)", affected_documents=[LINK])
            .transition(ChangeTransition.ANALYZE, actor=USER)
            .transition(
                ChangeTransition.APPROVE,
                actor=USER,
                decision_date="2026-12-15",
                decision_medium="signature",
            )
        )
        with backend.unit(STUDY_A) as repos:
            repos.change_requests.save(decided)
        with backend.unit(STUDY_A) as repos:
            read = repos.change_requests.get(project, added.id)

        assert read == decided
        assert (read.decision_date, read.decision_medium) == (
            date(2026, 12, 15),
            DecisionMedium.SIGNATURE,
        )

    def test_adding_to_a_project_of_another_study_is_project_not_found(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)

        with pytest.raises(ChangeProjectNotFound):
            with backend.unit(STUDY_B) as repos:
                repos.change_requests.add(project, a_change(project))

    def test_another_study_neither_reads_nor_writes_the_changes(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        with backend.unit(STUDY_A) as repos:
            added = repos.change_requests.add(project, a_change(project))

        with backend.unit(STUDY_B) as repos:
            assert repos.change_requests.list(project) == []
            assert repos.change_requests.get(project, added.id) is None
            repos.change_requests.save(added.edit(cause="Intruder (sample)"))

        with backend.unit(STUDY_A) as repos:
            assert repos.change_requests.get(project, added.id) == added
