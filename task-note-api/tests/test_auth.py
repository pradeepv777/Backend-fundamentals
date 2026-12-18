from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_refresh_token
from app.models import UserRole
from tests.conftest import create_user_and_headers


async def test_register_login_refresh_and_me(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "password": "password123", "full_name": "Alice"},
    )
    assert reg.status_code == 201
    assert reg.json()["role"] == "user"

    dup = await client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "password": "password123", "full_name": "Alice"},
    )
    assert dup.status_code == 409

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "password123"},
    )
    assert login.status_code == 200
    tokens = login.json()

    me = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}
    )
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    refreshed = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refreshed.status_code == 200
    assert "access_token" in refreshed.json()


async def test_auth_failures(client: AsyncClient, db_session: AsyncSession) -> None:
    user, headers = await create_user_and_headers(db_session, "bob@example.com", UserRole.USER)

    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "bob@example.com", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    bad_token = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid"})
    assert bad_token.status_code == 401

    # Access token cannot be used on refresh endpoint, and refresh token cannot be used on /me
    refresh_tok = create_refresh_token(user.id, user.role.value)
    wrong_type_me = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {refresh_tok}"}
    )
    assert wrong_type_me.status_code == 401

    access_tok = headers["Authorization"].split(" ")[1]
    wrong_type_refresh = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": access_tok}
    )
    assert wrong_type_refresh.status_code == 401
