from dataclasses import dataclass
import os
from pathlib import Path


@dataclass(frozen=True)
class AppPaths:
    root: Path

    @classmethod
    def for_current_user(cls) -> "AppPaths":
        local_app_data = os.environ.get("LOCALAPPDATA")
        base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
        return cls(base / "DeskFlow")

    @property
    def settings(self) -> Path:
        return self.root / "config" / "settings.json"

    @property
    def workspace(self) -> Path:
        return self.root / "data" / "workspace.db"

    @property
    def vault(self) -> Path:
        return self.root / "data" / "vault.db"

    @property
    def log(self) -> Path:
        return self.root / "logs" / "deskflow.log"

    def prepare(self) -> None:
        for name in ("data", "config", "backups", "logs", "cache"):
            (self.root / name).mkdir(parents=True, exist_ok=True)
