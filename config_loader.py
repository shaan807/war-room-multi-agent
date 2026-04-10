import json
from functools import lru_cache
from pathlib import Path
from typing import Any


@lru_cache(maxsize=16)
def load_config(file_name: str) -> Any:
    config_path = Path(__file__).resolve().parent / "config" / file_name
    with config_path.open("r", encoding="utf-8") as f:
        return json.load(f)
