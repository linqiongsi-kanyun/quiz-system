import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from database import init_db, AsyncSessionLocal
from routers.auth import ensure_default_admin, router as auth_router
from routers.knowledge import router as knowledge_router
from routers.banks import router as banks_router
from routers.questions import router as questions_router
from routers.exams import router as exams_router
from routers.quiz import router as quiz_router
from config import HOST, PORT
from pathlib import Path

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    async with AsyncSessionLocal() as db:
        await ensure_default_admin(db)
    print("✅ 数据库初始化完成")
    yield

app = FastAPI(title="以考促学答题系统", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(knowledge_router)
app.include_router(banks_router)
app.include_router(questions_router)
app.include_router(exams_router)
app.include_router(quiz_router)

static_dir = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

@app.get("/")
async def index():
    return FileResponse(str(static_dir / "admin.html"))

@app.get("/quiz/{exam_id}")
async def quiz_page(exam_id: int):
    return FileResponse(str(static_dir / "quiz.html"))

@app.get("/quiz")
async def quiz_index():
    return FileResponse(str(static_dir / "quiz.html"))

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/ping")
async def ping():
    return "pong"

if __name__ == "__main__":
    uvicorn.run("main:app", host=HOST, port=PORT, reload=False)
