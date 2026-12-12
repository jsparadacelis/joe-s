"""Preliminary-package routes (RGB-35): the exit deliverable of phase 3 and its promotion.

Reading is open to any member of the study; saving needs an edition of the project and
promoting the project director of that project (both decided by the central policy, in the use
cases), always in phase 3. The team writes the package: these three routes are the only ones.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend.app.api.dependencies import (
    PreliminaryPackageUnitOfWork,
    PromotePreliminaryPackageUnitOfWork,
    UpdatePreliminaryPackageUnitOfWork,
    preliminary_package_unit_of_work,
    promote_preliminary_package_unit_of_work,
    request_context,
    update_preliminary_package_unit_of_work,
)
from backend.app.lifecycle.domain.errors import NoAuthority
from backend.app.preliminary.domain.errors import (
    PackageFieldError,
    PackageNotEditable,
    PackageNotFound,
    ProjectNotFound,
    PromotionRejected,
)
from backend.app.preliminary.domain.preliminary_package import ProjectPackage
from backend.app.study.domain.context import RequestContext

router = APIRouter(prefix="/api/projects/{code}/preliminary-package", tags=["preliminary"])

Context = Annotated[RequestContext, Depends(request_context)]
ReadUnit = Annotated[PreliminaryPackageUnitOfWork, Depends(preliminary_package_unit_of_work)]
UpdateUnit = Annotated[
    UpdatePreliminaryPackageUnitOfWork, Depends(update_preliminary_package_unit_of_work)
]
PromoteUnit = Annotated[
    PromotePreliminaryPackageUnitOfWork, Depends(promote_preliminary_package_unit_of_work)
]

_STATUS = {NoAuthority: 403, PackageNotEditable: 409}


# Typed as Any on purpose: the domain validates the fields, so every bad value answers with its
# own error code and gets audited.
class PackageUpdateInput(BaseModel):
    fields: Any = None


def _package_json(package: ProjectPackage) -> dict[str, Any]:
    found = package.completeness
    return {
        "code": package.code,
        "phase": package.phase,
        "frozen_version": package.frozen_version,
        "fields": package.fields,
        "completeness": {
            "missing": found.missing,
            "alternatives_studied": found.alternatives_studied,
            "target_cost_set": found.target_cost_set,
            "materiality_links_added": found.materiality_links_added,
            "client_approval_recorded": found.client_approval_recorded,
            "complete": found.complete,
        },
        "permissions": {
            "can_edit": package.permissions.can_edit,
            "can_promote": package.permissions.can_promote,
        },
    }


def _not_found(error: ProjectNotFound | PackageNotFound) -> HTTPException:
    return HTTPException(404, detail={"code": error.code, "message": error.message})


def _rejection(error: Any) -> HTTPException:
    detail: dict[str, Any] = {"code": error.code, "message": error.message}
    if isinstance(error, PackageFieldError):
        detail["field"] = error.field
    elif hasattr(error, "details"):
        detail.update(error.details())
    return HTTPException(_STATUS.get(type(error), 422), detail=detail)


@router.get("")
def get_package(code: str, context: Context, open_unit: ReadUnit) -> dict:
    try:
        with open_unit(context) as reader:
            package = reader.read(context, code)
    except (ProjectNotFound, PackageNotFound) as error:
        raise _not_found(error) from error
    return _package_json(package)


@router.put("")
def update_package(
    code: str, body: PackageUpdateInput, context: Context, open_unit: UpdateUnit
) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, body.fields)
    except ProjectNotFound as error:
        raise _not_found(error) from error
    # The transaction has already committed: the rejection is audited before responding.
    if result.error is not None:
        raise _rejection(result.error)
    return _package_json(result.package)


@router.post("/promote")
def promote_package(code: str, context: Context, open_unit: PromoteUnit) -> dict:
    try:
        with open_unit(context) as promoter:
            result = promoter.execute(context, code)
    except ProjectNotFound as error:
        raise _not_found(error) from error
    except PromotionRejected as rejected:
        raise _rejection(rejected.error) from rejected
    # The transaction has already committed: the rejection is audited before responding.
    if result.error is not None:
        raise _rejection(result.error)
    transition = result.transition
    return {
        "code": code,
        "action": transition.action,
        "previous_phase": transition.previous_phase,
        "current_phase": transition.current_phase,
        "frozen_version": transition.frozen_version,
        "package": _package_json(result.package),
    }
