from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from pathlib import Path
from fastapi.staticfiles import StaticFiles


app = FastAPI(title="BME Asset Management")

from app.routers import (
    auth, checklists, complaints, duty, equipment, lookups,
    maintenance, notifications, overview, users, vendors,
)

app.include_router(auth.router)
app.include_router(equipment.router)
app.include_router(overview.router)
app.include_router(lookups.router)
app.include_router(complaints.router)
app.include_router(duty.router)
app.include_router(notifications.router)
app.include_router(maintenance.router)
app.include_router(checklists.router)
app.include_router(vendors.router)
app.include_router(users.router)

@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}



STATIC = Path(__file__).resolve().parent.parent / "static"

from fastapi.responses import RedirectResponse


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/ui/")
app.mount("/ui", StaticFiles(directory=STATIC, html=True), name="ui")