from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "DocuVerify IDP"
    app_version: str = "1.0.0"

    database_url: str = "sqlite:///./data/idp.db"
    app_data_dir: str = "./data"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173"

    max_upload_mb: int = 15
    max_batch_files: int = 10
    math_tolerance: float = 1.00
    stale_days_threshold: int = 180
    fuzzy_dup_threshold: int = 78

    # Optional explicit path to tesseract binary (useful on Windows)
    tesseract_cmd: str = ""
    # Allows built-in demo scanned image to demonstrate full workflow when Tesseract binary isn't installed locally
    enable_demo_ocr_fallback: bool = True

    # Optional AI structured extraction fallback (disabled by default — zero cost)
    ai_fallback_provider: str = ""
    gemini_api_key: str = ""
    openai_api_key: str = ""

    @property
    def data_path(self) -> Path:
        return Path(self.app_data_dir).resolve()

    @property
    def uploads_dir(self) -> Path:
        return self.data_path / "uploads"

    @property
    def previews_dir(self) -> Path:
        return self.data_path / "previews"

    @property
    def demo_dir(self) -> Path:
        return self.data_path / "demo"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def normalized_database_url(self) -> str:
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql://", 1)
        return url

    @property
    def ai_enabled(self) -> bool:
        provider = self.ai_fallback_provider.strip().lower()
        if provider == "gemini" and self.gemini_api_key.strip():
            return True
        if provider == "openai" and self.openai_api_key.strip():
            return True
        return False

    def ensure_dirs(self) -> None:
        self.data_path.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        self.previews_dir.mkdir(parents=True, exist_ok=True)
        self.demo_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
