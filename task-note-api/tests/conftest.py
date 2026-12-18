from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models import User, UserRole

test_engine = create_async_engine(settings.TEST_DATABASE_URL, poolclass=NullPool)
TestSessionFactory = async_sessionmaker(test_engine, expire_on_commit=False)


@pytest.fixture(scope="session", autouse=True)
async def setup_test_db() -> AsyncGenerator[None]:
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await test_engine.dispose()


@pytest.fixture(autouse=True)
async def clean_tables() -> AsyncGenerator[None]:
    yield
    async with test_engine.begin() as conn:
        await conn.execute(text("TRUNCATE TABLE tasks, notes, users RESTART IDENTITY CASCADE"))


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession]:
    async with TestSessionFactory() as session:
        yield session


@pytest.fixture
async def client() -> AsyncGenerator[AsyncClient]:
    async def override_get_db() -> AsyncGenerator[AsyncSession]:
        async with TestSessionFactory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


async def create_user_and_headers(
    db: AsyncSession, email: str, role: UserRole = UserRole.USER
) -> tuple[User, dict[str, str]]:
    user = User(
        email=email,
        hashed_password=hash_password("password123"),
        full_name=email.split("@")[0],
        role=role,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    token = create_access_token(user.id, user.role.value)
    return user, {"Authorization": f"Bearer {token}"}
