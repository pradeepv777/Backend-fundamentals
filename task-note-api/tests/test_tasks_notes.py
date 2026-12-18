from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import create_user_and_headers


async def test_task_crud_filtering_pagination_and_isolation(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, alice_headers = await create_user_and_headers(db_session, "alice@example.com")
    _, bob_headers = await create_user_and_headers(db_session, "bob@example.com")

    t1 = await client.post(
        "/api/v1/tasks",
        json={"title": "Write tests", "status": "todo", "priority": "high"},
        headers=alice_headers,
    )
    assert t1.status_code == 201
    task_id = t1.json()["id"]

    await client.post(
        "/api/v1/tasks",
        json={"title": "Deploy app", "status": "done", "priority": "low"},
        headers=alice_headers,
    )

    # Filtering + pagination
    filtered = await client.get("/api/v1/tasks?status=todo&limit=1&offset=0", headers=alice_headers)
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["title"] == "Write tests"

    # Cross-user isolation
    assert (await client.get(f"/api/v1/tasks/{task_id}", headers=bob_headers)).status_code == 404
    assert (
        await client.patch(f"/api/v1/tasks/{task_id}", json={"status": "done"}, headers=bob_headers)
    ).status_code == 404
    assert (await client.delete(f"/api/v1/tasks/{task_id}", headers=bob_headers)).status_code == 404

    # Owner update + delete
    patched = await client.patch(
        f"/api/v1/tasks/{task_id}", json={"status": "in_progress"}, headers=alice_headers
    )
    assert patched.status_code == 200
    assert patched.json()["status"] == "in_progress"

    deleted = await client.delete(f"/api/v1/tasks/{task_id}", headers=alice_headers)
    assert deleted.status_code == 204
    assert (await client.get(f"/api/v1/tasks/{task_id}", headers=alice_headers)).status_code == 404


async def test_note_crud_and_isolation(client: AsyncClient, db_session: AsyncSession) -> None:
    _, alice_headers = await create_user_and_headers(db_session, "alice@example.com")
    _, bob_headers = await create_user_and_headers(db_session, "bob@example.com")

    created = await client.post(
        "/api/v1/notes",
        json={"title": "SQL Notes", "content": "Use EXPLAIN ANALYZE", "is_pinned": True},
        headers=alice_headers,
    )
    assert created.status_code == 201
    note_id = created.json()["id"]

    listed = await client.get("/api/v1/notes?is_pinned=true", headers=alice_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    assert (await client.get(f"/api/v1/notes/{note_id}", headers=bob_headers)).status_code == 404

    patched = await client.patch(
        f"/api/v1/notes/{note_id}", json={"is_pinned": False}, headers=alice_headers
    )
    assert patched.status_code == 200
    assert patched.json()["is_pinned"] is False

    deleted = await client.delete(f"/api/v1/notes/{note_id}", headers=alice_headers)
    assert deleted.status_code == 204
