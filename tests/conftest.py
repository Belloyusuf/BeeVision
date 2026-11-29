"""
BeeVision — shared pytest fixtures.

All tests in the project can use these fixtures without importing them.
pytest discovers this file automatically via conftest.py convention.
"""

import pytest
from django.test import Client
from rest_framework.test import APIClient


# ---------------------------------------------------------------------------
# User fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def user_factory(db):
    """
    Factory function that creates User instances.

    Usage:
        def test_something(user_factory):
            user = user_factory(username="operator1")
            admin = user_factory(username="admin1", is_staff=True)
    """
    from django.contrib.auth import get_user_model
    User = get_user_model()

    created: list = []

    def make_user(
        username="testuser",
        password="TestPassword123!",
        email=None,
        is_staff=False,
        is_superuser=False,
        **kwargs,
    ):
        email = email or f"{username}@beevision.test"
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            is_staff=is_staff,
            is_superuser=is_superuser,
            **kwargs,
        )
        created.append(user)
        return user

    yield make_user

    # Teardown — created users are cleaned up by the DB transaction rollback,
    # but explicit cleanup avoids issues when using `--reuse-db`.
    for user in created:
        try:
            user.delete()
        except Exception:
            pass


@pytest.fixture
def regular_user(user_factory):
    """A plain authenticated user with no special permissions."""
    return user_factory(username="regular_user")


@pytest.fixture
def staff_user(user_factory):
    """A staff user (can access Django admin)."""
    return user_factory(username="staff_user", is_staff=True)


# ---------------------------------------------------------------------------
# Client fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def client():
    """Standard Django test client (unauthenticated)."""
    return Client()


@pytest.fixture
def authenticated_client(client, regular_user):
    """Django test client logged in as a regular user."""
    client.force_login(regular_user)
    return client


@pytest.fixture
def api_client():
    """DRF APIClient (unauthenticated)."""
    return APIClient()


@pytest.fixture
def authenticated_api_client(api_client, regular_user):
    """DRF APIClient authenticated as a regular user."""
    api_client.force_authenticate(user=regular_user)
    return api_client


@pytest.fixture
def admin_api_client(api_client, staff_user):
    """DRF APIClient authenticated as a staff user."""
    api_client.force_authenticate(user=staff_user)
    return api_client
