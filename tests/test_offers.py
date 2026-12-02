import pytest
from sqlalchemy.exc import IntegrityError
from main import User, Order, Offer, get_password_hash

def _make_user(username="driver1", role="driver"):
    return User(
        username=username,
        hashed_password=get_password_hash("password123"),
        role=role,
    )

def _make_passenger(username="passenger1"):
    return User(
        username=username,
        hashed_password=get_password_hash("password123"),
        role="passenger",
    )

def _make_order(passenger_id=1):
    return Order(
        passenger_id=passenger_id,
        pickup="ул. Ленина, 1",
        dropoff="ул. Пушкина, 10",
        price=500.0,
    )

def _make_offer(order_id=1, driver_id=1, driver_price=450.0, arrival_time="5 мин"):
    return Offer(
        order_id=order_id,
        driver_id=driver_id,
        driver_price=driver_price,
        arrival_time=arrival_time,
    )

def test_add_offer(session):
    passenger = _make_passenger()
    driver = _make_user()
    session.add_all([passenger, driver])
    session.commit()
    order = _make_order(passenger.id)
    session.add(order)
    session.commit()
    offer = _make_offer(order.id, driver.id)
    session.add(offer)
    session.commit()
    result = session.query(Offer).first()
    assert result is not None
    assert result.driver_price == 450.0
    assert result.arrival_time == "5 мин"

def test_get_offer_by_id(session):
    passenger = _make_passenger()
    driver = _make_user()
    session.add_all([passenger, driver])
    session.commit()
    order = _make_order(passenger.id)
    session.add(order)
    session.commit()
    offer = _make_offer(order.id, driver.id)
    session.add(offer)
    session.commit()
    result = session.query(Offer).filter_by(id=offer.id).first()
    assert result is not None
    assert result.id == offer.id

def test_get_driver_offers(session):
    passenger = _make_passenger()
    driver1 = _make_user("driver1", "driver")
    driver2 = _make_user("driver2", "driver")
    session.add_all([passenger, driver1, driver2])
    session.commit()
    order = _make_order(passenger.id)
    session.add(order)
    session.commit()
    session.add_all([
        _make_offer(order.id, driver1.id, 450.0, "5 мин"),
        _make_offer(order.id, driver1.id, 400.0, "3 мин"),
        _make_offer(order.id, driver2.id, 480.0, "7 мин"),
    ])
    session.commit()
    result = session.query(Offer).filter_by(driver_id=driver1.id).all()
    assert len(result) == 2
    assert all(o.driver_id == driver1.id for o in result)

def test_get_order_offers(session):
    passenger = _make_passenger()
    driver1 = _make_user("driver1", "driver")
    driver2 = _make_user("driver2", "driver")
    session.add_all([passenger, driver1, driver2])
    session.commit()
    order = _make_order(passenger.id)
    session.add(order)
    session.commit()
    session.add_all([
        _make_offer(order.id, driver1.id, 450.0, "5 мин"),
        _make_offer(order.id, driver2.id, 480.0, "7 мин"),
    ])
    session.commit()
    result = session.query(Offer).filter_by(order_id=order.id).all()
    assert len(result) == 2

def test_change_offer_status(session):
    passenger = _make_passenger()
    driver = _make_user()
    session.add_all([passenger, driver])
    session.commit()
    order = _make_order(passenger.id)
    session.add(order)
    session.commit()
    offer = _make_offer(order.id, driver.id)
    session.add(offer)
    session.commit()
    offer.status = "accepted"
    session.commit()
    result = session.query(Offer).filter_by(id=offer.id).first()
    assert result.status == "accepted"

def test_delete_offer(session):
    passenger = _make_passenger()
    driver = _make_user()
    session.add_all([passenger, driver])
    session.commit()
    order = _make_order(passenger.id)
    session.add(order)
    session.commit()
    offer = _make_offer(order.id, driver.id)
    session.add(offer)
    session.commit()
    session.delete(offer)
    session.commit()
    result = session.query(Offer).filter_by(id=offer.id).first()
    assert result is None

def test_offer_nonexistent_order(session):
    driver = _make_user()
    session.add(driver)
    session.commit()
    offer = _make_offer(99999, driver.id)
    session.add(offer)
    with pytest.raises(IntegrityError):
        session.commit()

def test_offer_nonexistent_driver(session):
    passenger = _make_passenger()
    session.add(passenger)
    session.commit()
    order = _make_order(passenger.id)
    session.add(order)
    session.commit()
    offer = _make_offer(order.id, 99999)
    session.add(offer)
    with pytest.raises(IntegrityError):
        session.commit()

def test_offer_default_status(session):
    passenger = _make_passenger()
    driver = _make_user()
    session.add_all([passenger, driver])
    session.commit()
    order = _make_order(passenger.id)
    session.add(order)
    session.commit()
    offer = _make_offer(order.id, driver.id)
    session.add(offer)
    session.commit()
    result = session.query(Offer).filter_by(id=offer.id).first()
    assert result.status == "pending"