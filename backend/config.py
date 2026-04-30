from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "MAPT-Forge"
    app_version: str = "0.1.0"
    host: str = "0.0.0.0"
    port: int = 8000
    adb_host: str = "127.0.0.1"
    adb_port: int = 5037

    class Config:
        env_file = ".env"


settings = Settings()

