"""Auth, session and role tests through the FastAPI application."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from alembic import command
from sqlalchemy import select, update

from app.core.security import create_access_token, decode_token, hash_refresh_token
from app.models import RefreshToken, Role, RolePermission, User, UserRole, UserSession
from app.services.auth_service import auth_service

CREDENTIALS = {"email": "Alice@example.com", "password": "test-password"}
SIGNUP = {"first_name": "Alice", "username": "Alice", **CREDENTIALS}


async def request(client, method, path, *, token=None, status=200, **kwargs):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = await client.request(method, f"auth/{path}", headers=headers, **kwargs)
    assert response.status_code == status, response.text
    return response.json().get("data")


@pytest.fixture(autouse=True)
async def user(client):
    return await request(client, "POST", "signup", json=SIGNUP, status=201)


async def login(client, **extra):
    return await request(client, "POST", "login", json={**CREDENTIALS, **extra})


async def refresh(client, token, status=200):
    return await request(
        client, "POST", "refresh", json={"refresh_token": token}, status=status
    )


async def assert_invalidated(client, tokens):
    await request(client, "GET", "sessions", token=tokens["access_token"], status=401)
    await refresh(client, tokens["refresh_token"], status=401)


async def test_rbac_migration_backfills_existing_users(db, user, migrate):
    await migrate(command.downgrade, "9cd63a107612")
    await migrate()
    roles = (await db.execute(select(UserRole.user_id, UserRole.role))).all()
    assert roles == [(UUID(user["id"]), "user")]


async def test_role_management_and_immediate_revocation(client, db, user):
    alice = (await login(client))["access_token"]
    await request(client, "GET", "roles", status=401)
    await request(client, "GET", "roles", token=alice, status=403)
    bob = await request(
        client, "POST", "signup", status=201,
        json={**SIGNUP, "username": "bob", "email": "bob@example.com",
              "roles": ["admin"], "permissions": ["roles:manage"]},
    )
    bob_token = (await login(client, email=bob["email"]))["access_token"]
    path = f"users/{bob['id']}/roles"
    profile = await request(client, "GET", "me", token=bob_token)
    assert profile["roles"] == ["user"]
    assert profile["permissions"] == []
    await request(client, "PUT", path + "/admin", token=bob_token, status=403)
    async with db.begin():
        db.add(UserRole(user_id=UUID(user["id"]), role="admin"))
    catalog = await request(client, "GET", "roles", token=alice)
    assert catalog["admin"] == ["roles:manage", "roles:read"]
    await request(client, "GET", f"users/{uuid4()}/roles", token=alice, status=404)
    await request(client, "GET", path, token=bob_token, status=403)
    await request(client, "DELETE", path + "/user", token=alice, status=403)
    await request(client, "PUT", path + "/unknown", token=alice, status=404)
    await request(client, "PUT", f"users/{uuid4()}/roles/admin", token=alice, status=404)
    await request(
        client, "DELETE", f"users/{user['id']}/roles/admin", token=alice, status=403
    )
    for _ in range(2):
        granted = await request(client, "PUT", path + "/admin", token=alice)
        assert granted["roles"] == ["admin", "user"]
    assert await request(client, "GET", path, token=bob_token) == granted
    for _ in range(2):
        revoked = await request(client, "DELETE", path + "/admin", token=alice)
        assert revoked == {"roles": ["user"], "permissions": []}
    await request(client, "GET", "roles", token=bob_token, status=403)
    await request(client, "POST", "logout", token=alice)
    await request(client, "GET", "roles", token=alice, status=401)


async def test_read_only_role_cannot_modify_assignments(client, db, user):
    async with db.begin():
        db.add(Role(name="auditor"))
        await db.flush()
        db.add(RolePermission(role="auditor", permission="roles:read"))
        db.add(UserRole(user_id=UUID(user["id"]), role="auditor"))
    token = (await login(client))["access_token"]
    await request(client, "GET", "roles", token=token)
    await request(client, "PUT", f"users/{uuid4()}/roles/admin", token=token, status=403)


async def test_signup_login_and_credentials(client, db, user):
    assert user["email"] == "alice@example.com"
    assert user["username"] == "alice"
    assert "hashed_password" not in user
    for change in ({"username": "bob"}, {"email": "bob@example.com"}):
        await request(client, "POST", "signup", json={**SIGNUP, **change}, status=409)
    await request(
        client, "POST", "login", json={**CREDENTIALS, "password": "wrong-password"}, status=401
    )
    result = await login(client, email="alice@example.com")
    assert result["user"]["id"] == user["id"]
    assert "hashed_password" not in result["user"]
    assert result["token_type"] == "bearer"
    profile = await request(client, "GET", "me", token=result["access_token"])
    assert profile["id"] == user["id"]
    assert "hashed_password" not in profile
    password_hash = await db.scalar(select(User.hashed_password))
    stored_hash = await db.scalar(select(RefreshToken.token_hash))
    assert password_hash != CREDENTIALS["password"]
    assert stored_hash == hash_refresh_token(result["refresh_token"])


async def test_invalid_inputs_and_wrong_token_types(client):
    for path, payload, secret in (
        ("signup", {**SIGNUP, "password": "pwd-42"}, "pwd-42"),
        ("login", {**CREDENTIALS, "password": "pwd-42"}, "pwd-42"),
        ("refresh", {"refresh_token": ["private-value"]}, "private-value"),
    ):
        response = await client.post(f"auth/{path}", json=payload)
        assert response.status_code == 422
        assert secret not in response.text

    tokens = await login(client)
    for token in (None, "malformed", tokens["refresh_token"]):
        await request(client, "GET", "sessions", token=token, status=401)
    for token in ("malformed", tokens["access_token"]):
        await refresh(client, token, status=401)


async def test_expired_token_and_invalid_session_id(client):
    tokens = await login(client)
    claims = decode_token(tokens["access_token"], "access")
    expired = create_access_token(
        claims["sub"], claims["sid"], expires_at=datetime.now(UTC) - timedelta(minutes=1)
    )
    malformed = create_access_token(claims["sub"], "invalid-id")
    for token in (expired, malformed):
        await request(client, "GET", "me", token=token, status=401)


async def test_failed_rotation_rolls_back_and_allows_retry(client, db, monkeypatch):
    original = await login(client)

    async def fail_commit():
        raise RuntimeError("commit failed")

    monkeypatch.setattr(db, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="commit failed"):
        await auth_service.refresh_tokens(db, original["refresh_token"])
    assert not db.in_transaction()
    records = (await db.scalars(select(RefreshToken))).all()
    assert len(records) == 1
    assert records[0].used_at is None
    assert records[0].replaced_by_id is None
    await refresh(client, original["refresh_token"])


async def test_refresh_rotation_and_replay_revoke_only_one_session(client, db):
    original = await login(client)
    other = await login(client)
    rotated = await refresh(client, original["refresh_token"])
    assert original["access_token"] != rotated["access_token"]
    assert original["refresh_token"] != rotated["refresh_token"]
    old = await db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_refresh_token(original["refresh_token"])
        )
    )
    assert old.used_at is not None
    assert old.revoked_at is not None
    replacement = await db.get(RefreshToken, old.replaced_by_id)
    assert replacement.token_hash == hash_refresh_token(rotated["refresh_token"])
    await request(client, "GET", "sessions", token=rotated["access_token"])
    await refresh(client, original["refresh_token"], status=401)
    await assert_invalidated(client, rotated)
    await request(client, "GET", "sessions", token=original["access_token"], status=401)
    await refresh(client, other["refresh_token"])


async def test_refresh_cannot_extend_the_absolute_deadline(client, db):
    tokens = await login(client)
    deadline = datetime.now(UTC) + timedelta(minutes=1)
    async with db.begin():
        await db.execute(update(UserSession).values(absolute_expires_at=deadline))
    rotated = await refresh(client, tokens["refresh_token"])
    for kind in ("access", "refresh"):
        claims = decode_token(rotated[f"{kind}_token"], expected_type=kind)
        assert claims["exp"] <= deadline.timestamp()
    session = await db.scalar(select(UserSession))
    assert session.expires_at == session.absolute_expires_at


async def test_logout_and_logout_all(client, db):
    first = await login(client)
    second = await login(client)
    await request(client, "POST", "logout", token=first["access_token"])
    await assert_invalidated(client, first)
    third = await login(client)
    await request(client, "POST", "logout-all", token=second["access_token"])
    await assert_invalidated(client, second)
    await assert_invalidated(client, third)
    for model in (RefreshToken, UserSession):
        unrevoked = select(model.id).where(model.revoked_at.is_(None))
        assert await db.scalar(unrevoked) is None


async def test_sessions_are_scoped_to_owner(client):
    laptop = await login(client, device_name="Laptop")
    phone = await login(client, device_name="Phone")
    bob = {"email": "bob@example.com", "username": "bob"}
    await request(client, "POST", "signup", json={**SIGNUP, **bob}, status=201)
    stranger = await login(client, email=bob["email"])

    sessions = await request(client, "GET", "sessions", token=laptop["access_token"])
    assert len(sessions) == 2
    by_name = {item["device_name"]: item for item in sessions}
    assert by_name["Laptop"]["is_current"]
    assert not by_name["Phone"]["is_current"]
    target = f"sessions/{by_name['Phone']['session_id']}"
    await request(client, "DELETE", target, token=stranger["access_token"], status=404)
    await request(client, "GET", "sessions", token=phone["access_token"])
    await request(client, "DELETE", target, token=laptop["access_token"])
    await assert_invalidated(client, phone)
    await request(client, "DELETE", target, token=laptop["access_token"], status=404)
    remaining = await request(client, "GET", "sessions", token=laptop["access_token"])
    assert [s["device_name"] for s in remaining] == ["Laptop"]
    await request(client, "POST", "logout-all", token=laptop["access_token"])
    await assert_invalidated(client, laptop)
    await refresh(client, stranger["refresh_token"])


async def test_logout_after_rotation_revokes_the_entire_session(client):
    original = await login(client)
    rotated = await refresh(client, original["refresh_token"])
    await request(client, "POST", "logout", token=rotated["access_token"])
    await assert_invalidated(client, original)
    await assert_invalidated(client, rotated)
    await request(client, "POST", "logout", token=rotated["access_token"], status=401)


async def test_inactive_user_cannot_access_login_or_refresh(client, db):
    tokens = await login(client)
    async with db.begin():
        await db.execute(update(User).values(is_active=False))
    await assert_invalidated(client, tokens)
    await request(client, "POST", "login", json=CREDENTIALS, status=403)


@pytest.mark.parametrize("field", ["expires_at", "absolute_expires_at"])
async def test_session_inactivity_and_absolute_expiry(client, db, field):
    past = datetime.now(UTC) - timedelta(days=1)
    tokens = await login(client)
    async with db.begin():
        await db.execute(update(UserSession).values({field: past}))
    await assert_invalidated(client, tokens)
