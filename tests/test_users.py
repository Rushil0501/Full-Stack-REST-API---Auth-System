"""
tests/test_users.py
Integration tests for user and admin endpoints.
"""
import pytest
from httpx import AsyncClient

from app.models.user import User


async def _login(client: AsyncClient, email: str, password: str) -> dict:
    resp = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    return resp.json()


@pytest.mark.asyncio
class TestUserMe:
    async def test_get_me(self, client: AsyncClient, regular_user: User):
        tokens = await _login(client, regular_user.email, "Password1")
        resp = await client.get(
            "/api/v1/users/me",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["email"] == regular_user.email
        assert data["role"] == "user"

    async def test_get_me_unauthenticated(self, client: AsyncClient):
        resp = await client.get("/api/v1/users/me")
        assert resp.status_code == 401

    async def test_update_me(self, client: AsyncClient, regular_user: User):
        tokens = await _login(client, regular_user.email, "Password1")
        resp = await client.put(
            "/api/v1/users/me",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
            json={"full_name": "Updated Name"},
        )
        assert resp.status_code == 200
        assert resp.json()["full_name"] == "Updated Name"


@pytest.mark.asyncio
class TestAdmin:
    async def test_list_users_as_admin(self, client: AsyncClient, admin_user: User):
        tokens = await _login(client, admin_user.email, "Admin1234")
        resp = await client.get(
            "/api/v1/admin/users",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "items" in body
        assert body["total"] >= 1

    async def test_list_users_forbidden_for_user(
        self, client: AsyncClient, regular_user: User
    ):
        tokens = await _login(client, regular_user.email, "Password1")
        resp = await client.get(
            "/api/v1/admin/users",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        assert resp.status_code == 403

    async def test_get_user_by_id(self, client: AsyncClient, admin_user: User, regular_user: User):
        tokens = await _login(client, admin_user.email, "Admin1234")
        resp = await client.get(
            f"/api/v1/admin/users/{regular_user.id}",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        assert resp.status_code == 200
        assert resp.json()["email"] == regular_user.email

    async def test_deactivate_user(
        self, client: AsyncClient, admin_user: User, regular_user: User
    ):
        tokens = await _login(client, admin_user.email, "Admin1234")
        resp = await client.put(
            f"/api/v1/admin/users/{regular_user.id}",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
            json={"is_active": False},
        )
        assert resp.status_code == 200
        assert resp.json()["is_active"] is False

    async def test_get_nonexistent_user(self, client: AsyncClient, admin_user: User):
        import uuid
        tokens = await _login(client, admin_user.email, "Admin1234")
        resp = await client.get(
            f"/api/v1/admin/users/{uuid.uuid4()}",
            headers={"Authorization": f"Bearer {tokens['access_token']}"},
        )
        assert resp.status_code == 404
