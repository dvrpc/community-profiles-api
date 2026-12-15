from fastapi import APIRouter, Depends, HTTPException, status

from schemas.computed_variable import ComputedVariableBase, ComputedVariableTest
from services.auth import require_admin
from services.revalidate import revalidate_all
import repository.computed_variable_repository as variable_repo
import services.computed_variable as variable_service

router = APIRouter(prefix="/computed-variable")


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
    existing = await variable_repo.find_by_name(body.name)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Computed variable '{body.name}' already exists",
        )
    res = await variable_repo.create(body.model_dump())
    result = await variable_service.refresh_variable(res["id"])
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
    name_conflict = await variable_repo.find_by_name(body.name)
    if name_conflict and name_conflict["id"] != id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Computed variable '{body.name}' already exists",
        )
    await variable_repo.update(id, body.model_dump())
    result = await variable_service.refresh_variable(id)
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
