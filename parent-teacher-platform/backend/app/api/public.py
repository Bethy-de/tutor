from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.serializers import public_job
from app.core.config import get_settings
from app.database.session import get_db
from app.models import AdminSetting, Job, Neighborhood, ParentRequest, SubCity
from app.services.errors import NotFound
from app.services.workflow import OPEN_FOR_APPLICATIONS

router = APIRouter(tags=["public"])


@router.get("/config")
def config(db: Session = Depends(get_db)):
    values = {r.key: r.value for r in db.scalars(select(AdminSetting))}
    return {"bot_username": get_settings().telegram_bot_username,
            "platform_name": values.get("platform_name") or "Temari Bet",
            "support_phone": values.get("support_phone", "")}


@router.get("/locations")
def locations(db: Session = Depends(get_db)):
    cities = db.scalars(select(SubCity).where(SubCity.is_active).order_by(SubCity.name)
                        .options(selectinload(SubCity.neighborhoods)))
    return [{"id": c.id, "name": c.name,
             "neighborhoods": [{"id": n.id, "name": n.name} for n in c.neighborhoods if n.is_active]}
            for c in cities]


@router.get("/jobs")
def jobs(sub_city_id: int | None = None, neighborhood_id: int | None = None, min_rate: float | None = None,
         max_days: int | None = None, max_hours: float | None = None, page: int = 1,
         db: Session = Depends(get_db)):
    q = (select(Job).join(ParentRequest, ParentRequest.job_id == Job.id)
         .join(Neighborhood, Neighborhood.id == ParentRequest.neighborhood_id)
         .where(Job.status.in_(OPEN_FOR_APPLICATIONS)))
    for value, clause in (
        (sub_city_id, lambda v: Neighborhood.sub_city_id == v),
        (neighborhood_id, lambda v: Neighborhood.id == v),
        (min_rate, lambda v: Job.hourly_rate >= v),
        (max_days, lambda v: Job.days_per_week <= v),
        (max_hours, lambda v: Job.hours_per_day <= v),
    ):
        if value is not None:
            q = q.where(clause(value))
    q = q.order_by(Job.published_at.desc()).offset((max(page, 1) - 1) * 30).limit(30)
    return [public_job(j) for j in db.scalars(q)]


@router.get("/jobs/{job_id}")
def job(job_id: int, db: Session = Depends(get_db)):
    j = db.get(Job, job_id)
    if not j or not j.published_at:
        raise NotFound("Job not found")
    return public_job(j)
