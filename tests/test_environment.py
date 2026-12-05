"""Smoke tests verifying the Phase 2 reproducible Python 3.12 environment."""

import importlib
import sys
from pathlib import Path

from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parent.parent

REQUIRED_PACKAGES = (
    "fastapi",
    "uvicorn",
    "pydantic",
    "pydantic_settings",
    "sqlalchemy",
    "psycopg",
    "redis",
    "celery",
    "pytest",
    "httpx",
    "dotenv",
)

REQUIRED_ENV_KEYS = (
    "APP_NAME",
    "APP_VERSION",
    "APP_ENV",
    "API_V1_PREFIX",
    "DEFAULT_POLICY_VERSION",
    "DATABASE_URL",
    "REDIS_URL",
    "CELERY_BROKER_URL",
    "CELERY_RESULT_BACKEND",
)


def test_python_version_is_3_12() -> None:
    """Verify the active test interpreter runs Python 3.12."""
    assert sys.version_info[:2] == (3, 12), f"Expected Python 3.12, got {sys.version}"


def test_required_packages_importable() -> None:
    """Verify every initial Phase 2 dependency can be imported."""
    for module_name in REQUIRED_PACKAGES:
        module = importlib.import_module(module_name)
        assert module is not None


def test_env_example_contains_required_keys() -> None:
    """Verify .env.example exists and defines core configuration variables."""
    env_example = PROJECT_ROOT / ".env.example"
    assert env_example.is_file(), ".env.example must exist at the repository root"

    values = dotenv_values(env_example)
    for key in REQUIRED_ENV_KEYS:
        assert key in values and values[key], f"Missing or empty key in .env.example: {key}"


def test_requirements_txt_pins_core_dependencies() -> None:
    """Verify requirements.txt exists and pins Phase 2 dependencies with '=='."""
    requirements_file = PROJECT_ROOT / "requirements.txt"
    assert requirements_file.is_file(), "requirements.txt must exist at the repository root"

    lines = [
        line.strip().lower()
        for line in requirements_file.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    pinned_packages = {line.split("==", 1)[0].split("[", 1)[0] for line in lines if "==" in line}

    expected = {
        "fastapi",
        "uvicorn",
        "pydantic",
        "pydantic-settings",
        "sqlalchemy",
        "psycopg",
        "redis",
        "celery",
        "pytest",
        "httpx",
        "python-dotenv",
    }
    missing = expected - pinned_packages
    assert not missing, f"Unpinned or missing dependencies in requirements.txt: {sorted(missing)}"
