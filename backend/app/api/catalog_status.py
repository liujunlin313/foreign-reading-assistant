from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.services.catalog_jobs import status

router = APIRouter(tags=["catalog"])


@router.get("/catalog/status")
def collection_status(db: Session = Depends(get_db)):
    return {"jobs": status(db)}
