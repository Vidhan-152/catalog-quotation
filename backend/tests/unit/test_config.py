
import pytest
from pydantic import ValidationError

import app.core.config as config
from app.core.config import BACKEND_DIR, Settings, get_settings


VALID_SECRET = "this-is-a-valid-secret-key-with-32-characters"


@pytest.fixture(autouse=True)
def clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def required_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///test.db")
    monkeypatch.setenv("SECRET_KEY", VALID_SECRET)


def test_secret_key_shorter_than_32_characters(monkeypatch, required_env):
    monkeypatch.setenv("SECRET_KEY", "x" * 31)

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)

    assert ("SECRET_KEY",) in [
        error["loc"] for error in exc_info.value.errors()
    ]


def test_secret_key_exactly_32_characters(monkeypatch, required_env):
    monkeypatch.setenv("SECRET_KEY", "x" * 32)

    settings = Settings(_env_file=None)

    assert len(settings.SECRET_KEY.get_secret_value()) == 32


def test_relative_upload_directory_resolves_to_backend(
    monkeypatch, required_env
):
    monkeypatch.setenv("UPLOAD_DIRECTORY", "test_uploads")

    settings = Settings(_env_file=None)

    assert settings.UPLOAD_DIRECTORY.is_absolute()
    assert settings.UPLOAD_DIRECTORY == BACKEND_DIR / "test_uploads"


def test_absolute_upload_directory_remains_unchanged(
    monkeypatch, required_env, tmp_path
):
    absolute_path = tmp_path / "uploads"
    monkeypatch.setenv("UPLOAD_DIRECTORY", str(absolute_path))

    settings = Settings(_env_file=None)

    assert settings.UPLOAD_DIRECTORY == absolute_path


def test_missing_database_url_raises_error(monkeypatch, required_env):
    monkeypatch.delenv("DATABASE_URL")

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)

    assert ("DATABASE_URL",) in [
        error["loc"] for error in exc_info.value.errors()
    ]


def test_get_settings_returns_same_object(monkeypatch, required_env):
    # Make the cached accessor independent of the real .env file.
    monkeypatch.setattr(
        config,
        "Settings",
        lambda: Settings(_env_file=None),
    )

    settings_1 = get_settings()
    settings_2 = get_settings()

    assert settings_1 is settings_2


def test_cors_allowed_origins_parses_json(monkeypatch, required_env):
    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        '["http://localhost:5173", "http://localhost:3000"]'
    )

    settings = Settings(_env_file=None)

    assert settings.CORS_ALLOWED_ORIGINS == [
        "http://localhost:5173",
        "http://localhost:3000",
    ]


def test_similarity_threshold_above_one_is_rejected(
    monkeypatch, required_env
):
    monkeypatch.setenv("RETRIEVAL_SIMILARITY_THRESHOLD", "1.5")

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)

    assert ("RETRIEVAL_SIMILARITY_THRESHOLD",) in [
        error["loc"] for error in exc_info.value.errors()
    ]
