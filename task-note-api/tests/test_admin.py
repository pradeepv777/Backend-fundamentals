from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import UserRole
from tests.conftest import create_user_and_headers


async def test_admin_rbac_and_user_deactivation(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    user, user_headers = await create_user_and_headers(
        db_session, "user@example.com", UserRole.USER
    )
    admin, admin_headers = await create_user_and_headers(
        db_session, "admin@example.com", UserRole.ADMIN
    )

    # Regular user blocked from admin routes
    assert (await client.get("/api/v1/admin/users", headers=user_headers)).status_code == 403
    assert (
        await client.patch(f"/api/v1/admin/users/{user.id}/deactivate", headers=user_headers)
    ).status_code == 403

    # Admin lists users
    users_resp = await client.get("/api/v1/admin/users", headers=admin_headers)
    assert users_resp.status_code == 200
    assert users_resp.json()["total"] == 2

    # Admin cannot deactivate themselves
    self_deact = await client.patch(
        f"/api/v1/admin/users/{admin.id}/deactivate", headers=admin_headers
    )
    assert self_deact.status_code == 400

    # Admin deactivates regular user -> user loses access immediately
    deact = await client.patch(f"/api/v1/admin/users/{user.id}/deactivate", headers=admin_headers)
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    assert (await client.get("/api/v1/auth/me", headers=user_headers)).status_code == 403
    assert (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "user@example.com", "password": "password123"},
        )
    ).status_code == 403

    # Reactivate
    act = await client.patch(f"/api/v1/admin/users/{user.id}/activate", headers=admin_headers)
    assert act.status_code == 200
    assert act.json()["is_active"] is True
