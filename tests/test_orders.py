import pytest
from sqlalchemy.exc import IntegrityError
from main import User, Order, get_password_hash

def _make_user(username="passenger1", role="passenger"):
    return User(
        username=username,
        hashed_password=get_password_hash("password123"),
        role=role,
    )

def _make_order(passenger_id=1, pickup="ул. Ленина, 1", dropoff="ул. Пушкина, 10", price=500.0):
    return Order(
        passenger_id=passenger_id,
        pickup=pickup,
        dropoff=dropoff,
        price=price,
    )

def test_add_order(session):
    user = _make_user()
    session.add(user)
    session.commit()
    order = _make_order(user.id)
    session.add(order)
    session.commit()
    result = session.query(Order).first()
    assert result is not None
    assert result.pickup == "ул. Ленина, 1"
    assert result.dropoff == "ул. Пушкина, 10"
    assert result.price == 500.0

def test_get_order_by_id(session):
    user = _make_user()
    session.add(user)
    session.commit()
    order = _make_order(user.id)
    session.add(order)
    session.commit()
    result = session.query(Order).filter_by(id=order.id).first()
    assert result is not None
    assert result.id == order.id

def test_get_passenger_orders(session):
    user1 = _make_user("pass1", "passenger")
    user2 = _make_user("pass2", "passenger")
    session.add_all([user1, user2])
    session.commit()
    session.add_all([
        _make_order(user1.id, "ул. 1", "ул. 2", 100.0),
        _make_order(user1.id, "ул. 3", "ул. 4", 200.0),
        _make_order(user2.id, "ул. 5", "ул. 6", 300.0),
    ])
    session.commit()
    result = session.query(Order).filter_by(passenger_id=user1.id).all()
    assert len(result) == 2
    assert all(o.passenger_id == user1.id for o in result)

def test_change_order_status(session):
    user = _make_user()
    session.add(user)
    session.commit()
    order = _make_order(user.id)
    session.add(order)
    session.commit()
    order.status = "accepted"
    session.commit()
    result = session.query(Order).filter_by(id=order.id).first()
    assert result.status == "accepted"

def test_delete_order(session):
    user = _make_user()
    session.add(user)
    session.commit()
    order = _make_order(user.id)
    session.add(order)
    session.commit()
    session.delete(order)
    session.commit()
    result = session.query(Order).filter_by(id=order.id).first()
    assert result is None

def test_order_nonexistent_passenger(session):
    order = _make_order(99999)
    session.add(order)
    with pytest.raises(IntegrityError):
        session.commit()

def test_order_default_status(session):
    user = _make_user()
    session.add(user)
    session.commit()
    order = _make_order(user.id)
    session.add(order)
    session.commit()
    result = session.query(Order).filter_by(id=order.id).first()
    assert result.status == "open"