"""pytest 공용 픽스처."""

import pytest

from src.data import generate_synthetic_panel


@pytest.fixture(scope="session")
def panel():
    return generate_synthetic_panel(n=1500, seed=7)
