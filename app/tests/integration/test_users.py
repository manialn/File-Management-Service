import pytest
from fastapi import status
from app.core.security import verify_password
from app.models import File,FileVersion,User


@pytest.mark.asyncio
async def test_get_me(client,create_user):
    user = await create_user()

    login_response = await client.post(
        "/auth/login",
        data={
            "username": user.email,
            "password": "StrongPassword123",
        },
    )

    assert login_response.status_code == status.HTTP_200_OK

    token = login_response.json()["access_token"]

    response = await client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["id"] == str(user.id)
    assert response.json()["email"] == user.email
    assert response.json()["is_active"] is True
    assert response.json()["is_email_verified"] is True
    assert "hashed_password" not in response.json()


@pytest.mark.asyncio
async def test_get_me_unauthorized(client):
    response = await client.get("/users/me")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.asyncio
async def test_change_password(client,create_user):
    user = await create_user()

    login_response = await client.post(
        "/auth/login",
        data={
            "username": user.email,
            "password": "StrongPassword123",
        },
    )

    assert login_response.status_code == status.HTTP_200_OK

    token = login_response.json()["access_token"]

    response = await client.patch(
        "/users/me/password",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "current_password": "StrongPassword123",
            "new_password": "NewStrongPassword123",
        },
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["message"] == "Password changed successfully"
    assert verify_password("NewStrongPassword123", user.hashed_password)
    assert not verify_password("StrongPassword123", user.hashed_password)


@pytest.mark.asyncio
async def test_change_password_wrong_current_password(client,create_user):
    user = await create_user()

    login_response = await client.post(
        "/auth/login",
        data={
            "username": user.email,
            "password": "StrongPassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = await client.patch(
        "/users/me/password",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "current_password": "WrongPassword123",
            "new_password": "NewStrongPassword123",
        },
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["detail"] == "Current password is incorrect"
    assert verify_password("StrongPassword123", user.hashed_password)


@pytest.mark.asyncio
async def test_change_password_same_as_current(client,create_user):
    user = await create_user()

    login_response = await client.post(
        "/auth/login",
        data={
            "username": user.email,
            "password": "StrongPassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = await client.patch(
        "/users/me/password",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "current_password": "StrongPassword123",
            "new_password": "StrongPassword123",
        },
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json()["detail"] == "New password must be different from current password"
    assert verify_password("StrongPassword123", user.hashed_password)


@pytest.mark.asyncio
async def test_change_password_unauthorized(client):
    response = await client.patch(
        "/users/me/password",
        json={
            "current_password": "StrongPassword123",
            "new_password": "NewStrongPassword123",
        },
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.asyncio
async def test_change_password_revokes_refresh_tokens(client,create_user,db_session):
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4

    from app.models import RefreshToken

    user = await create_user()

    active_token = RefreshToken(
        user_id=user.id,
        jti=uuid4(),
        token_family=uuid4(),
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )

    revoked_token = RefreshToken(
        user_id=user.id,
        jti=uuid4(),
        token_family=uuid4(),
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        revoked_at=datetime.now(timezone.utc),
    )

    db_session.add_all([active_token, revoked_token])
    await db_session.commit()

    original_revoked_at = revoked_token.revoked_at

    login_response = await client.post(
        "/auth/login",
        data={
            "username": user.email,
            "password": "StrongPassword123",
        },
    )

    token = login_response.json()["access_token"]

    response = await client.patch(
        "/users/me/password",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "current_password": "StrongPassword123",
            "new_password": "NewStrongPassword123",
        },
    )

    assert response.status_code == status.HTTP_200_OK

    await db_session.refresh(active_token)
    await db_session.refresh(revoked_token)

    assert active_token.revoked_at is not None
    assert revoked_token.revoked_at == original_revoked_at

@pytest.mark.asyncio
async def test_delete_user(client,create_user,db_session,monkeypatch):
    user = await create_user()

    file = File(user_id=user.id, filename="test.pdf")
    db_session.add(file)
    await db_session.flush()

    version = FileVersion(
        file_id=file.id,
        version_number=1,
        storage_key="test/test.pdf",
        content_type="application/pdf",
        file_size=1024,
        checksum="a" * 64,
    )
    db_session.add(version)
    await db_session.commit()

    deleted_objects = []

    async def mock_delete_file(bucket_name, object_key):
        deleted_objects.append(object_key)

    monkeypatch.setattr(
        "app.services.users_service.delete_file",
        mock_delete_file,
    )

    login = await client.post(
        "/auth/login",
        data={"username": user.email, "password": "StrongPassword123"},
    )
    token = login.json()["access_token"]

    response = await client.delete(
        "/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["message"] == "Account deleted successfully"
    assert deleted_objects == ["test/test.pdf"]
    assert await db_session.get(User, user.id) is None

@pytest.mark.asyncio
async def test_delete_user(client, create_user, db_session, monkeypatch):
    user = await create_user()

    file = File(user_id=user.id, filename="test.pdf")
    db_session.add(file)
    await db_session.flush()

    version = FileVersion(
        file_id=file.id,
        version_number=1,
        storage_key="test/test.pdf",
        content_type="application/pdf",
        file_size=1024,
        checksum="a" * 64,
    )
    db_session.add(version)
    await db_session.commit()

    deleted_objects = []

    async def mock_delete_file(bucket_name, object_key):
        deleted_objects.append(object_key)

    monkeypatch.setattr(
        "app.services.users_service.delete_file",
        mock_delete_file,
    )

    login = await client.post(
        "/auth/login",
        data={"username": user.email, "password": "StrongPassword123"},
    )
    token = login.json()["access_token"]

    response = await client.delete(
        "/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["message"] == "Account deleted successfully"
    assert deleted_objects == ["test/test.pdf"]
    assert await db_session.get(User, user.id) is None

@pytest.mark.asyncio
async def test_delete_user(client, create_user, db_session, monkeypatch):
    user = await create_user()

    file = File(user_id=user.id, filename="test.pdf")
    db_session.add(file)
    await db_session.flush()

    version = FileVersion(
        file_id=file.id,
        version_number=1,
        storage_key="test/test.pdf",
        content_type="application/pdf",
        file_size=1024,
        checksum="a" * 64,
    )
    db_session.add(version)
    await db_session.commit()

    deleted_objects = []

    async def mock_delete_file(bucket_name, object_key):
        deleted_objects.append(object_key)

    monkeypatch.setattr(
        "app.services.users_service.delete_file",
        mock_delete_file,
    )

    login = await client.post(
        "/auth/login",
        data={"username": user.email, "password": "StrongPassword123"},
    )
    token = login.json()["access_token"]

    response = await client.delete(
        "/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.json()["message"] == "Account deleted successfully"
    assert deleted_objects == ["test/test.pdf"]
    assert await db_session.get(User, user.id) is None
