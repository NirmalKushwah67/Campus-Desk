import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_settings_rejects_placeholder_and_short_secret_key():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, secret_key="change-this-to-a-random-secret-key")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, secret_key="too-short-secret")

    valid = Settings(_env_file=None, secret_key="a" * 32)
    assert len(valid.secret_key) == 32
