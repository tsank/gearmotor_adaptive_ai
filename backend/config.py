from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Gear-Motor Adaptive AI Orchestration"
    scenario_directory: Path = Path(__file__).resolve().parent.parent / "scenarios"

    model_config = SettingsConfigDict(env_prefix="GEARMOTOR_", env_file=".env")


settings = Settings()
