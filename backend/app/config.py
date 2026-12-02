from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv

BACKEND_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_ROOT = BACKEND_ROOT.parent

# Load .env from backend/ or workspace root if present (local dev)
load_dotenv(BACKEND_ROOT / ".env")
load_dotenv(WORKSPACE_ROOT / ".env")


def detect_serverless_runtime() -> bool:
    """
    Detects Vercel / AWS Lambda serverless execution or a read-only code bundle (`/var/task`).
    Avoids writing probe files into `BACKEND_ROOT` so local `uvicorn --reload` never loops.
    """
    if any(
        os.getenv(k)
        for k in ("VERCEL", "VERCEL_ENV", "AWS_LAMBDA_FUNCTION_NAME", "AWS_EXECUTION_ENV")
    ):
        return True
    return not os.access(BACKEND_ROOT, os.W_OK)


IS_SERVERLESS: bool = detect_serverless_runtime()
SERVERLESS_WRITABLE_ROOT: Path = Path(tempfile.gettempdir()) / "cityverse"


def _resolve_writable_path(raw: str, default_rel: str) -> Path:
    """
    Resolves runtime mutable paths (`db_path`, `artifacts_dir`, `results_dir`).
    On Vercel / Lambda (`/var/task` read-only), relative paths (including values copied
    from `.env.example` like `./data/evidence_complete.db`) and `/var/task/*` paths are
    automatically remapped under `/tmp/cityverse/` so `Errno 30 Read-only file system`
    can never occur.
    """
    cleaned = raw.strip()
    p = Path(cleaned) if cleaned else Path(default_rel)

    if IS_SERVERLESS:
        tmp_root = Path(tempfile.gettempdir()).resolve()
        if p.is_absolute():
            try:
                resolved = p.resolve()
                if str(resolved).startswith(str(tmp_root)):
                    return resolved
            except OSError:
                pass
            return (SERVERLESS_WRITABLE_ROOT / p.name).resolve()
        # Strip leading `./` cleanly and anchor inside `/tmp/cityverse`
        rel_clean = str(p).lstrip("./\\") or default_rel
        return (SERVERLESS_WRITABLE_ROOT / rel_clean).resolve()

    return p if p.is_absolute() else (BACKEND_ROOT / p).resolve()


def ensure_writable_dir(target: Path, fallback_subpath: str) -> Path:
    """Creates `target` directory, falling back to `/tmp/cityverse/<fallback_subpath>` on OSError."""
    try:
        target.mkdir(parents=True, exist_ok=True)
        return target
    except OSError:
        fallback = (SERVERLESS_WRITABLE_ROOT / fallback_subpath).resolve()
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


@dataclass
class RuntimeSettings:
    is_serverless: bool = field(default_factory=lambda: IS_SERVERLESS)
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
        default_factory=lambda: _resolve_writable_path(
            os.getenv("EVIDENCE_DB_PATH", ""),
            "data/evidence_complete.db",
        )
    )
    artifacts_dir: Path = field(
        default_factory=lambda: _resolve_writable_path(
            os.getenv("EVIDENCE_ARTIFACTS_DIR", ""),
            "data/artifacts",
        )
    )
    results_dir: Path = field(
        default_factory=lambda: _resolve_writable_path(
            os.getenv("EVIDENCE_RESULTS_DIR", ""),
            "results",
        )
    )

    def ensure_runtime_dirs(self) -> None:
        db_parent = ensure_writable_dir(self.db_path.parent, "data")
        if db_parent != self.db_path.parent:
            self.db_path = db_parent / self.db_path.name
        self.artifacts_dir = ensure_writable_dir(self.artifacts_dir, "data/artifacts")
        self.results_dir = ensure_writable_dir(self.results_dir, "results")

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


# Zero disk writes at module import time so serverless cold-start INIT never fails
settings = RuntimeSettings()
