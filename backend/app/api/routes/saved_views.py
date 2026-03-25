from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.db.saved_views import create_saved_view, delete_saved_view, list_saved_views, update_saved_view
from app.schemas.saved_views import SavedViewCreateRequest, SavedViewResponse, SavedViewUpdateRequest


router = APIRouter(prefix="/workspace/views", tags=["workspace"])


@router.get("/", response_model=list[SavedViewResponse])
def list_saved_views_route(route: str | None = Query(default=None)):
    views = list_saved_views()
    if route:
        views = [view for view in views if view.get("route") == route]
    return views


@router.post("/", response_model=SavedViewResponse)
def create_saved_view_route(request: SavedViewCreateRequest):
    return create_saved_view(name=request.name, route=request.route, filters=request.filters)


@router.put("/{view_id}", response_model=SavedViewResponse)
def update_saved_view_route(view_id: str, request: SavedViewUpdateRequest):
    updated = update_saved_view(view_id, request.model_dump(exclude_none=True))
    if updated is None:
        raise HTTPException(status_code=404, detail="Saved view not found")
    return updated


@router.delete("/{view_id}")
def delete_saved_view_route(view_id: str):
    if not delete_saved_view(view_id):
        raise HTTPException(status_code=404, detail="Saved view not found")
    return {"ok": True}
