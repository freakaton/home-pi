from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    brand: str = "Home Pi"

    prowlarr_url: str = "http://prowlarr:9696/prowlarr"
    prowlarr_api_key: str

    transmission_url: str = "http://transmission:9091/transmission/rpc"

    jellyfin_url: str = "http://jellyfin:8096/jellyfin"
    jellyfin_api_key: str = ""

    movies_dir: str = "/mnt/external_ssd/Movies"
    tv_dir: str = "/mnt/external_ssd/TV_Shows"

    data_dir: str = "/data"

    compose_profiles: str = ""

    def profile_enabled(self, profile: str) -> bool:
        return profile in {name.strip() for name in self.compose_profiles.split(",")}


settings = Settings()  # type: ignore[call-arg]
