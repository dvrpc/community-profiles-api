from fastapi import APIRouter, Depends, HTTPException, status

from schemas.computed_variable import ComputedVariableBase, ComputedVariableTest
from services.auth import require_admin
from services.revalidate import revalidate_all
import repository.computed_variable_repository as variable_repo
import services.computed_variable as variable_service

router = APIRouter(prefix="/computed-variable")


async def _reject_name_conflict(
    name: str,
    scope_level: str,
    exclude_id: int | None = None,
):
    existing = await variable_repo.find_by_name(name)
    conflicts = [
        row
        for row in existing
        if row["id"] != exclude_id
        and (
            scope_level == "global"
            or row["scope_level"] == "global"
            or row["scope_level"] == scope_level
        )
    ]
    if not conflicts:
        return

    if scope_level == "global":
        detail = (
            f"Computed variable '{name}' already exists; "
            "global variable names must be unique across all scopes"
        )
    elif any(row["scope_level"] == "global" for row in conflicts):
        detail = (
            f"Computed variable name '{name}' is reserved by a global variable"
        )
    else:
        detail = (
            f"Computed variable '{name}' already exists for {scope_level} scope"
        )
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=detail,
    )


@router.get("")
async def get_computed_variables():
    return await variable_repo.find_all()


@router.post("/test")
async def test_computed_variable(
    body: ComputedVariableTest,
    admin=Depends(require_admin),
):
    try:
        return await variable_service.test_computed_variable(body)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Query failed: {exc}",
        ) from exc


@router.post("/refresh")
async def refresh_all_computed_variables(admin=Depends(require_admin)):
    await variable_service.refresh_all()
    revalidate_all()
    return {"status": "ok"}


@router.post("")
async def create_computed_variable(
    body: ComputedVariableBase,
    admin=Depends(require_admin),
):
    await _reject_name_conflict(body.name, body.scope_level)
    res = await variable_repo.create(body.model_dump())
    if not res:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create computed variable",
        )
    result = await variable_service.refresh_variable(res[0])
    revalidate_all()
    return result


@router.put("/{id}")
async def update_computed_variable(
    id: int,
    body: ComputedVariableBase,
    admin=Depends(require_admin),
):
    existing = await variable_repo.find_one(id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Computed variable not found",
        )
    await _reject_name_conflict(body.name, body.scope_level, exclude_id=id)
    needs_refresh = any(
        existing[field] != getattr(body, field)
        for field in ("definition", "engine", "scope_level")
    )
    await variable_repo.update(id, body.model_dump())
    if needs_refresh:
        result = await variable_service.refresh_variable(id)
    else:
        result = await variable_repo.find_one(id)
    revalidate_all()
    return result


@router.delete("/{id}")
async def delete_computed_variable(
    id: int,
    admin=Depends(require_admin),
):
    existing = await variable_repo.find_one(id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Computed variable not found",
        )
    res = await variable_repo.delete(id)
    revalidate_all()
    return res


@router.post("/{id}/refresh")
async def refresh_computed_variable(
    id: int,
    admin=Depends(require_admin),
):
    existing = await variable_repo.find_one(id)
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Computed variable not found",
        )
    result = await variable_service.refresh_variable(id)
    revalidate_all()
    return result
