from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # DB: DATABASE_URL이 있으면 그대로 쓰고, 없으면 Cloud SQL 소켓 설정으로 조립한다.
    database_url: str | None = None
    db_user: str = "cafe"
    db_pass: str = ""
    db_name: str = "cafe"
    instance_connection_name: str | None = None  # project:region:instance

    # CORS: 쉼표로 구분
    allowed_origins: str = "http://localhost:5173"

    # LLM: Ollama 고유 API (/api/chat). 예: http://localhost:11434 또는 Cloud Run 주소
    ollama_base_url: str | None = None
    ollama_model: str = "gemma4:e2b"
    # "google": Cloud Run 비공개 서비스 호출용 ID 토큰을 붙인다 / "none": 인증 없음(로컬)
    ollama_auth: str = "none"
    llm_timeout_seconds: float = 15.0  # 두 문장 이상 생성하므로 CPU 추론 여유
    llm_warmup_timeout_seconds: float = 120.0

    # 연습 메뉴 데이터 경로 (없으면 app/data/menu.json)
    menu_path: str | None = None

    # 실시간 시범(개입)에 AI 문장 다듬기를 쓸지. 0이면 규칙 문장으로 바로 답한다(시범이 즉시 나옴).
    # 켜면 이 초 안에 답이 없을 때 규칙 문장을 쓴다. CPU Ollama는 두 문장에 4~10초라 기본은 끔.
    intervene_llm_timeout_seconds: float = 0.0

    # 음성 안내 (Google Cloud Text-to-Speech, Chirp 3 HD)
    tts_enabled: bool = True
    tts_voice_ko: str = "ko-KR-Chirp3-HD-Aoede"
    tts_voice_en: str = "en-US-Chirp3-HD-Aoede"
    tts_speaking_rate: float = 0.92  # 어르신이 알아듣기 쉽게 조금 천천히
    tts_timeout_seconds: float = 8.0
    tts_max_per_minute: int = 120  # 캐시에 없는 문장을 새로 합성하는 횟수 (인스턴스당)
    tts_access_token: str | None = None  # 로컬 개발용. Cloud Run에서는 서비스 계정 토큰을 쓴다
    tts_quota_project: str | None = None  # 로컬에서 사용자 계정 토큰을 쓸 때 과금 프로젝트

    @property
    def sqlalchemy_url(self) -> str:
        if self.database_url:
            return self.database_url
        if self.instance_connection_name:
            return (
                f"postgresql+psycopg://{self.db_user}:{self.db_pass}@/{self.db_name}"
                f"?host=/cloudsql/{self.instance_connection_name}"
            )
        return "sqlite:///./local.db"

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
