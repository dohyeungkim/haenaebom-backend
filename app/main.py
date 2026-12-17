import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import models  # noqa: F401  (테이블 등록)
from app.config import get_settings
from app.db import Base, engine
from app.routers import catalog, practices, speech
from app.services.missions import load_missions

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    load_missions()  # 미션 데이터가 메뉴와 맞지 않으면 시작 단계에서 바로 실패
    yield


app = FastAPI(
    title="해내봄 교육용 키오스크 API",
    description="노약자 키오스크 주문 연습: 미션, 실시간 시범(F-01), 단계별 힌트(F-03), 채점과 재도전. "
                "실제 주문·결제는 하지 않습니다.",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().origins,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(catalog.router)
app.include_router(practices.router)
app.include_router(speech.router)


@app.get("/health", tags=["system"])
def health() -> dict:
    return {"status": "ok"}
