from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import admin, auth, notes, tasks
from app.core.database import get_db

app = FastAPI(title="Task & Note API", version="0.1.0")

app.include_router(auth.router)
app.include_router(tasks.router)
app.include_router(notes.router)
app.include_router(admin.router)


@app.get("/health", tags=["health"])
async def health(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    await db.execute(text("SELECT 1"))
    return {"status": "ok"}
