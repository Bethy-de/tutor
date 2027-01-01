from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import parent_user
from app.api.serializers import parent_view
from app.core.ratelimit import limit
from app.database.session import get_db
from app.models import ParentProfile, ParentRequest, User
from app.schemas import RequestIn
from app.services import workflow

router = APIRouter(prefix="/parent", tags=["parent"])


@router.post("/requests", status_code=201, dependencies=[Depends(limit("request", 10, 600))])
def create(body: RequestIn, user: User = Depends(parent_user), db: Session = Depends(get_db)):
    return parent_view(workflow.create_request(db, user, **body.model_dump()))


@router.get("/requests")
def mine(user: User = Depends(parent_user), db: Session = Depends(get_db)):
    q = (select(ParentRequest).join(ParentProfile, ParentProfile.id == ParentRequest.parent_id)
         .where(ParentProfile.user_id == user.id).order_by(ParentRequest.id.desc()))
    return [parent_view(r) for r in db.scalars(q)]
