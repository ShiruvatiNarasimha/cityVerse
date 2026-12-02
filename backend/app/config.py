from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv

BACKEND_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_ROOT = BACKEND_ROOT.parent

# Load .env from backend/ or workspace root if present
load_dotenv(BACKEND_ROOT / ".env")
load_dotenv(WORKSPACE_ROOT / ".env")


def _resolve_backend_path(raw: str, default_rel: str) -> Path:
    p = Path(raw.strip()) if raw.strip() else Path(default_rel)
    return p if p.is_absolute() else (BACKEND_ROOT / p).resolve()


@dataclass
class RuntimeSettings:
    scaledown_api_key: str = field(
        default_factory=lambda: os.getenv("SCALEDOWN_API_KEY", "").strip()
    )
    scaledown_api_url: str = field(
        default_factory=lambda: os.getenv(
            "SCALEDOWN_API_URL", "https://api.scaledown.xyz"
        )
        .strip()
        .rstrip("/")
    )
    scaledown_timeout_seconds: float = field(
        default_factory=lambda: float(os.getenv("SCALEDOWN_TIMEOUT_SECONDS", "20"))
    )
    openai_api_key: str = field(
        default_factory=lambda: os.getenv("OPENAI_API_KEY", "").strip()
    )
    openai_base_url: str = field(
        default_factory=lambda: os.getenv(
            "OPENAI_BASE_URL", "https://api.openai.com/v1"
        )
        .strip()
        .rstrip("/")
    )
    openai_model: str = field(
        default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
    )
    frontend_url: str = field(
        default_factory=lambda: os.getenv("FRONTEND_URL", "http://localhost:3000").strip()
    )
    cors_origins_raw: str = field(
        default_factory=lambda: os.getenv(
            "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
        ).strip()
    )
    db_path: Path = field(
        default_factory=lambda: _resolve_backend_path(
            os.getenv("EVIDENCE_DB_PATH", ""),
            "data/evidence_complete.db",
        )
    )
    artifacts_dir: Path = field(
        default_factory=lambda: _resolve_backend_path(
            os.getenv("EVIDENCE_ARTIFACTS_DIR", ""),
            "data/artifacts",
        )
    )

    @property
    def cors_origins(self) -> list[str]:
        origins = [
            o.strip().rstrip("/")
            for o in self.cors_origins_raw.split(",")
            if o.strip()
        ]
        if self.frontend_url:
            clean_fe = self.frontend_url.rstrip("/")
            if clean_fe not in origins:
                origins.append(clean_fe)
        return origins

    @property
    def has_scaledown_key(self) -> bool:
        return bool(self.scaledown_api_key)

    @property
    def masked_scaledown_key(self) -> str | None:
        if not self.scaledown_api_key:
            return None
        key = self.scaledown_api_key
        if len(key) <= 8:
            return "••••••••"
        return f"{key[:4]}••••{key[-4:]}"


settings = RuntimeSettings()
settings.db_path.parent.mkdir(parents=True, exist_ok=True)
settings.artifacts_dir.mkdir(parents=True, exist_ok=True)
