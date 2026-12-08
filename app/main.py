import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.database import Base, engine, SessionLocal
from app.models import *  # Register all SQLAlchemy models.
from app.seed import seed_database
from app.routers import admin, auth_routes, bookings, demo, pages, workspaces


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(title="WorkSpace", lifespan=lifespan)
if os.getenv("VERCEL") != "1":
    css_directory = Path(__file__).resolve().parent.parent / "public" / "css"
    app.mount("/css", StaticFiles(directory=str(css_directory)), name="css")

app.include_router(pages.router)
app.include_router(auth_routes.router)
app.include_router(workspaces.router)
app.include_router(bookings.router)
app.include_router(admin.router)
app.include_router(demo.router)
