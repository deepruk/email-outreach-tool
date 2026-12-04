"""Additive CRM API for Rohence Flow.

All records are account-scoped and use the existing session-cookie auth.
CRM state is deliberately separate from campaign delivery/sequence state.
"""
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from lib.db import db
from models.auth import UserPublic
from models.scheduler import new_id
from routers.auth import require_user

router = APIRouter(prefix="/crm", tags=["crm"], dependencies=[Depends(require_user)])

DEFAULT_STAGES = [
    {"id": "new-lead", "name": "New Lead", "position": 0, "kind": "open"},
    {"id": "contacted", "name": "Contacted", "position": 1, "kind": "open"},
    {"id": "interested", "name": "Interested", "position": 2, "kind": "open"},
    {"id": "meeting-booked", "name": "Meeting Booked", "position": 3, "kind": "open"},
    {"id": "proposal-sent", "name": "Proposal Sent", "position": 4, "kind": "open"},
    {"id": "negotiation", "name": "Negotiation", "position": 5, "kind": "open"},
    {"id": "closed-won", "name": "Closed Won", "position": 6, "kind": "won"},
    {"id": "closed-lost", "name": "Closed Lost", "position": 7, "kind": "lost"},
]
COLLECTIONS = {"contacts": "crm_contacts", "companies": "crm_companies", "deals": "crm_deals", "tasks": "crm_tasks"}


class CRMRecordCreate(BaseModel):
    model_config = ConfigDict(extra="allow")


class CRMRecordUpdate(BaseModel):
    model_config = ConfigDict(extra="allow")


class PipelineStage(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1, max_length=60)
    position: int = 0
    kind: str = "open"


def now() -> datetime:
    return datetime.now(timezone.utc)


async def record_activity(user_id: str, entity_type: str, entity_id: str, action: str, details: dict[str, Any] | None = None) -> None:
    await db.crm_activities.insert_one({
        "id": new_id(), "user_id": user_id, "entity_type": entity_type,
        "entity_id": entity_id, "action": action, "details": details or {},
        "created_at": now(),
    })


async def get_owned(collection: str, user_id: str, record_id: str) -> dict:
    row = await db[collection].find_one({"id": record_id, "user_id": user_id})
    if not row:
        raise HTTPException(status_code=404, detail="CRM record not found")
    row.pop("_id", None)
    return row


@router.get("/dashboard")
async def dashboard(user: UserPublic = Depends(require_user)) -> dict:
    uid = user.id
    contacts = await db.crm_contacts.count_documents({"user_id": uid})
    companies = await db.crm_companies.count_documents({"user_id": uid})
    open_deals = await db.crm_deals.count_documents({"user_id": uid, "stage_kind": "open"})
    won_deals = await db.crm_deals.find({"user_id": uid, "stage_kind": "won"}, {"value": 1}).to_list(10000)
    pipeline = await db.crm_deals.find({"user_id": uid, "stage_kind": "open"}, {"value": 1}).to_list(10000)
    tasks_due = await db.crm_tasks.count_documents({"user_id": uid, "status": {"$ne": "completed"}, "due_at": {"$lte": now()}})
    return {
        "contacts": contacts, "companies": companies, "open_deals": open_deals,
        "pipeline_value": sum(float(x.get("value") or 0) for x in pipeline),
        "won_value": sum(float(x.get("value") or 0) for x in won_deals),
        "tasks_due": tasks_due,
    }


@router.get("/stages")
async def get_stages(user: UserPublic = Depends(require_user)) -> list[dict]:
    row = await db.crm_pipeline_settings.find_one({"user_id": user.id})
    if not row:
        row = {"user_id": user.id, "stages": DEFAULT_STAGES, "updated_at": now()}
        await db.crm_pipeline_settings.insert_one(row)
    return sorted(row.get("stages", DEFAULT_STAGES), key=lambda s: s.get("position", 0))


@router.put("/stages")
async def update_stages(stages: list[PipelineStage], user: UserPublic = Depends(require_user)) -> list[dict]:
    if not stages:
        raise HTTPException(status_code=400, detail="At least one pipeline stage is required")
    normalized = []
    for i, stage in enumerate(stages):
        item = stage.model_dump()
        item["id"] = item.get("id") or new_id()
        item["position"] = i
        if item["kind"] not in {"open", "won", "lost"}:
            raise HTTPException(status_code=400, detail="Stage kind must be open, won, or lost")
        normalized.append(item)
    await db.crm_pipeline_settings.update_one(
        {"user_id": user.id},
        {"$set": {"stages": normalized, "updated_at": now()}, "$setOnInsert": {"user_id": user.id}},
        upsert=True,
    )
    return normalized


@router.get("/{resource}")
async def list_records(
    resource: str,
    q: str = Query(default="", max_length=120),
    limit: int = Query(default=100, ge=1, le=250),
    user: UserPublic = Depends(require_user),
) -> list[dict]:
    collection = COLLECTIONS.get(resource)
    if not collection:
        raise HTTPException(status_code=404, detail="Unknown CRM resource")
    query: dict[str, Any] = {"user_id": user.id}
    if q.strip():
        import re
        regex = {"$regex": re.escape(q.strip()), "$options": "i"}
        fields = {
            "contacts": ["name", "email", "company_name", "title"],
            "companies": ["name", "domain", "industry"],
            "deals": ["name", "contact_name", "company_name"],
            "tasks": ["title", "description"],
        }[resource]
        query["$or"] = [{field: regex} for field in fields]
    rows = await db[collection].find(query).sort("updated_at", -1).limit(limit).to_list(limit)
    for row in rows:
        row.pop("_id", None)
    return rows


@router.post("/{resource}", status_code=201)
async def create_record(resource: str, payload: CRMRecordCreate, user: UserPublic = Depends(require_user)) -> dict:
    collection = COLLECTIONS.get(resource)
    if not collection:
        raise HTTPException(status_code=404, detail="Unknown CRM resource")
    data = payload.model_dump()
    if resource == "contacts" and data.get("email"):
        data["email"] = data["email"].strip().lower()
        existing = await db[collection].find_one({"user_id": user.id, "email": data["email"]})
        if existing:
            raise HTTPException(status_code=409, detail="A contact with this email already exists")
    record = {"id": new_id(), "user_id": user.id, **data, "created_at": now(), "updated_at": now()}
    if resource == "deals":
        stage_id = record.get("stage_id") or "new-lead"
        stages = await get_stages(user)
        stage = next((s for s in stages if s["id"] == stage_id), stages[0])
        record.update({"stage_id": stage["id"], "stage_name": stage["name"], "stage_kind": stage["kind"]})
    if resource == "tasks":
        record.setdefault("status", "pending")
    await db[collection].insert_one(record)
    await record_activity(user.id, resource[:-1], record["id"], "created", {"name": record.get("name") or record.get("title") or record.get("email")})
    record.pop("_id", None)
    return record


@router.patch("/{resource}/{record_id}")
async def update_record(resource: str, record_id: str, payload: CRMRecordUpdate, user: UserPublic = Depends(require_user)) -> dict:
    collection = COLLECTIONS.get(resource)
    if not collection:
        raise HTTPException(status_code=404, detail="Unknown CRM resource")
    current = await get_owned(collection, user.id, record_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        return current
    if resource == "contacts" and "email" in changes and changes["email"]:
        changes["email"] = changes["email"].strip().lower()
        duplicate = await db[collection].find_one({"user_id": user.id, "email": changes["email"], "id": {"$ne": record_id}})
        if duplicate:
            raise HTTPException(status_code=409, detail="A contact with this email already exists")
    if resource == "deals" and "stage_id" in changes:
        stages = await get_stages(user)
        stage = next((s for s in stages if s["id"] == changes["stage_id"]), None)
        if not stage:
            raise HTTPException(status_code=400, detail="Unknown pipeline stage")
        changes.update({"stage_name": stage["name"], "stage_kind": stage["kind"]})
    changes["updated_at"] = now()
    await db[collection].update_one({"id": record_id, "user_id": user.id}, {"$set": changes})
    if resource == "deals" and current.get("stage_id") != changes.get("stage_id", current.get("stage_id")):
        await record_activity(user.id, "deal", record_id, "stage_changed", {"from": current.get("stage_name"), "to": changes.get("stage_name")})
    else:
        await record_activity(user.id, resource[:-1], record_id, "updated", {"fields": list(changes.keys())})
    return await get_owned(collection, user.id, record_id)


@router.delete("/{resource}/{record_id}", status_code=204)
async def delete_record(resource: str, record_id: str, user: UserPublic = Depends(require_user)) -> None:
    collection = COLLECTIONS.get(resource)
    if not collection:
        raise HTTPException(status_code=404, detail="Unknown CRM resource")
    await get_owned(collection, user.id, record_id)
    await db[collection].delete_one({"id": record_id, "user_id": user.id})
    await record_activity(user.id, resource[:-1], record_id, "deleted")


@router.get("/activity/recent")
async def recent_activity(limit: int = Query(default=100, ge=1, le=250), user: UserPublic = Depends(require_user)) -> list[dict]:
    rows = await db.crm_activities.find({"user_id": user.id}).sort("created_at", -1).limit(limit).to_list(limit)
    for row in rows:
        row.pop("_id", None)
    return rows
