"""配置加载：环境变量 > .env 文件 > 默认值。

刻意不引入 python-dotenv，保持核心零依赖；.env 的解析规则只支持
`KEY=VALUE` 与 `#` 注释，够用且可预期。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = PROJECT_ROOT / "data/out/docintel.db"
DEFAULT_SAMPLES = PROJECT_ROOT / "data/samples"
DEFAULT_OUT = PROJECT_ROOT / "data/out"


def _load_dotenv(path: Path) -> None:
    """把 .env 读进 os.environ（已存在的环境变量优先，不覆盖）。"""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


@dataclass
class Settings:
    db_path: Path = field(default_factory=lambda: DEFAULT_DB)
    sample_dir: Path = field(default_factory=lambda: DEFAULT_SAMPLES)
    out_dir: Path = field(default_factory=lambda: DEFAULT_OUT)

    llm_provider: str = "mock"          # mock | openai
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_model: str = "deepseek-chat"
    llm_api_key: str = ""
    llm_timeout: float = 30.0

    top_k: int = 4
    bm25_weight: float = 0.65           # 混合检索里 BM25 的权重，其余给词袋向量
    vector_dim: int = 256
    chunk_size: int = 400
    chunk_overlap: int = 80

    @property
    def vector_weight(self) -> float:
        return round(1.0 - self.bm25_weight, 4)

    @classmethod
    def load(cls, env_file: Path | None = None) -> "Settings":
        _load_dotenv(env_file or PROJECT_ROOT / ".env")
        env = os.environ

        def _path(key: str, default: Path) -> Path:
            raw = env.get(key)
            if not raw:
                return default
            p = Path(raw)
            return p if p.is_absolute() else PROJECT_ROOT / p

        return cls(
            db_path=_path("DOCINTEL_DB", DEFAULT_DB),
            sample_dir=_path("DOCINTEL_SAMPLE_DIR", DEFAULT_SAMPLES),
            out_dir=_path("DOCINTEL_OUT_DIR", DEFAULT_OUT),
            llm_provider=env.get("DOCINTEL_LLM_PROVIDER", "mock").strip().lower(),
            llm_base_url=env.get("DOCINTEL_LLM_BASE_URL", "https://api.deepseek.com/v1"),
            llm_model=env.get("DOCINTEL_LLM_MODEL", "deepseek-chat"),
            llm_api_key=env.get("DOCINTEL_LLM_API_KEY", ""),
            llm_timeout=float(env.get("DOCINTEL_LLM_TIMEOUT", "30")),
            top_k=int(env.get("DOCINTEL_TOP_K", "4")),
            bm25_weight=float(env.get("DOCINTEL_BM25_WEIGHT", "0.65")),
            chunk_size=int(env.get("DOCINTEL_CHUNK_SIZE", "400")),
            chunk_overlap=int(env.get("DOCINTEL_CHUNK_OVERLAP", "80")),
        )

    def ensure_dirs(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.out_dir.mkdir(parents=True, exist_ok=True)
