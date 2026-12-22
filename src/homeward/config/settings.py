"""Environment-aware configuration for dev, test and prod."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

SCHEMAS = ("landing", "bronze", "silver", "gold", "recon", "ops")

ENV_CATALOGS = {
    "dev": "homeward_dev",
    "test": "homeward_test",
    "prod": "homeward",
}


def project_root() -> Path:
    """Repository root, found by walking up from this file or the working directory."""
    override = os.environ.get("HOMEWARD_ROOT")
    if override:
        return Path(override).resolve()
    here = Path(__file__).resolve()
    for parent in [Path.cwd().resolve(), *here.parents]:
        if (parent / "src" / "homeward").is_dir() and (parent / "README.md").exists():
            return parent
    return Path.cwd().resolve()


@dataclass(frozen=True)
class Settings:
    env: str = "dev"
    catalog: str = "homeward_dev"
    landing_dir: Path = field(default_factory=lambda: project_root() / "landing")
    warehouse_dir: Path = field(default_factory=lambda: project_root() / "warehouse")
    use_unity_catalog: bool = False
    run_id: str = "local"
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_topic: str = "partner.bookings"

    def table(self, schema: str, name: str) -> str:
        """Fully qualified Unity Catalog table name."""
        if schema not in SCHEMAS:
            raise ValueError(f"Unknown schema {schema!r}; expected one of {SCHEMAS}")
        return f"{self.catalog}.{schema}.{name}"

    def path(self, schema: str, name: str) -> Path:
        """Local storage location used when Unity Catalog is not available."""
        if schema == "landing":
            return self.landing_dir / name
        return self.warehouse_dir / schema / name

    @property
    def volume_root(self) -> str:
        return f"/Volumes/{self.catalog}/landing/files"


def load_settings(env: str | None = None, **overrides) -> Settings:
    env = (env or os.environ.get("HOMEWARD_ENV") or "dev").lower()
    if env not in ENV_CATALOGS:
        raise ValueError(f"Unknown HOMEWARD_ENV {env!r}; expected one of {sorted(ENV_CATALOGS)}")
    catalog = os.environ.get("HOMEWARD_CATALOG") or os.environ.get("DATABRICKS_CATALOG") or ENV_CATALOGS[env]
    root = project_root()
    landing = Path(os.environ.get("LANDING_DIR") or os.environ.get("EXTRACTOR_LANDING_DIR") or root / "landing")
    warehouse = Path(os.environ.get("HOMEWARD_WAREHOUSE_DIR") or root / "warehouse")
    on_databricks = bool(os.environ.get("DATABRICKS_RUNTIME_VERSION"))
    use_uc = os.environ.get("HOMEWARD_USE_UNITY_CATALOG", "true" if on_databricks else "false").lower() == "true"
    values = dict(
        env=env,
        catalog=catalog,
        landing_dir=landing if landing.is_absolute() else root / landing,
        warehouse_dir=warehouse if warehouse.is_absolute() else root / warehouse,
        use_unity_catalog=use_uc,
        run_id=os.environ.get("HOMEWARD_RUN_ID", "local"),
        kafka_bootstrap_servers=os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),
        kafka_topic=os.environ.get("KAFKA_TOPIC_PARTNER_BOOKINGS", "partner.bookings"),
    )
    values.update(overrides)
    return Settings(**values)
