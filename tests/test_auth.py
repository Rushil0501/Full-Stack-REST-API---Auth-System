"""
tests/test_auth.py
Integration tests for authentication endpoints.
"""
import pytest
from httpx import AsyncClient

from app.models.user import User


@pytest.mark.asyncio
class TestRegister:
    async def test_register_success(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "newuser@example.com",
                "password": "Secure123",
                "full_name": "New User",
            },
        )
        assert resp.status_code == 201
        assert "message" in resp.json()

    async def test_register_duplicate_email(self, client: AsyncClient, regular_user: User):
        resp = await client.post(
            "/api/v1/auth/register",
            json={"email": regular_user.email, "password": "Secure123"},
        )
        assert resp.status_code == 409

    async def test_register_weak_password(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/register",
            json={"email": "weak@example.com", "password": "password"},
        )
        assert resp.status_code == 422

    async def test_register_invalid_email(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/register",
            json={"email": "not-an-email", "password": "Secure123"},
        )
        assert resp.status_code == 422


@pytest.mark.asyncio
class TestLogin:
    async def test_login_success(self, client: AsyncClient, regular_user: User):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": regular_user.email, "password": "Password1"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    async def test_login_wrong_password(self, client: AsyncClient, regular_user: User):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": regular_user.email, "password": "WrongPass1"},
        )
        assert resp.status_code == 401

    async def test_login_unknown_email(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "ghost@example.com", "password": "Password1"},
        )
        assert resp.status_code == 401


@pytest.mark.asyncio
class TestRefresh:
    async def test_refresh_success(self, client: AsyncClient, regular_user: User):
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": regular_user.email, "password": "Password1"},
        )
        refresh_token = login.json()["refresh_token"]

        resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert resp.status_code == 200
        assert "access_token" in resp.json()

    async def test_refresh_reuse_revoked(self, client: AsyncClient, regular_user: User):
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": regular_user.email, "password": "Password1"},
        )
        refresh_token = login.json()["refresh_token"]

        # Use once
        await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
        # Reuse – should fail (token is rotated/revoked)
        resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
        assert resp.status_code == 401

    async def test_refresh_invalid_token(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "totally-fake-token"},
        )
        assert resp.status_code == 401


@pytest.mark.asyncio
class TestPasswordReset:
    async def test_forgot_password_always_200(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/forgot-password",
            json={"email": "doesnotexist@example.com"},
        )
        assert resp.status_code == 200

    async def test_reset_password_invalid_token(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/reset-password",
            json={"token": "badtoken", "new_password": "NewPass123"},
        )
        assert resp.status_code == 400


@pytest.mark.asyncio
class TestHealthCheck:
    async def test_health(self, client: AsyncClient):
        resp = await client.get("/api/v1/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
