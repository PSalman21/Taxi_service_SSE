import pytest
from sqlalchemy.exc import IntegrityError
from main import User, get_password_hash, verify_password

def _make_user(username="testuser", role="passenger"):
    return User(
        username=username,
        hashed_password=get_password_hash("password123"),
        role=role,
    )

def test_add_user(session):
    user = _make_user()
    session.add(user)
    session.commit()
    result = session.query(User).filter_by(username="testuser").first()
    assert result is not None
    assert result.role == "passenger"

def test_get_user_by_id(session):
    user = _make_user("user1", "driver")
    session.add(user)
    session.commit()
    result = session.query(User).filter_by(id=user.id).first()
    assert result is not None
    assert result.username == "user1"
    assert result.role == "driver"

def test_find_user_by_username(session):
    user = _make_user("findme", "passenger")
    session.add(user)
    session.commit()
    result = session.query(User).filter_by(username="findme").first()
    assert result is not None
    assert result.id == user.id

def test_change_user_role(session):
    user = _make_user("roleuser", "passenger")
    session.add(user)
    session.commit()
    user.role = "driver"
    session.commit()
    result = session.query(User).filter_by(id=user.id).first()
    assert result.role == "driver"

def test_delete_user(session):
    user = _make_user("deleteuser", "passenger")
    session.add(user)
    session.commit()
    session.delete(user)
    session.commit()
    result = session.query(User).filter_by(username="deleteuser").first()
    assert result is None

def test_duplicate_username_raises(session):
    session.add(_make_user("duplicate", "passenger"))
    session.commit()
    session.add(_make_user("duplicate", "driver"))
    with pytest.raises(IntegrityError):
        session.commit()

def test_find_nonexistent_user(session):
    result = session.query(User).filter_by(username="nobody").first()
    assert result is None

def test_user_password_hash(session):
    user = _make_user("hashuser", "passenger")
    session.add(user)
    session.commit()
    result = session.query(User).filter_by(username="hashuser").first()
    assert result.hashed_password != "password123"
    assert verify_password("password123", result.hashed_password)
    assert not verify_password("wrong", result.hashed_password)