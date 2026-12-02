import os
import json
import asyncio
from datetime import datetime, timedelta
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine, Column, Integer, String, Float, ForeignKey
from sqlalchemy.orm import sessionmaker, declarative_base
import bcrypt
from jose import JWTError, jwt
from pydantic import BaseModel


SECRET_KEY = "your-super-secret-key-change-in-production"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 1440


SQLALCHEMY_DATABASE_URL = "sqlite:///./ride_hailing.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    hashed_password = Column(String)
    role = Column(String)

class Order(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True, index=True)
    passenger_id = Column(Integer, ForeignKey("users.id"))
    pickup = Column(String)
    dropoff = Column(String)
    price = Column(Float)
    status = Column(String, default="open")

class Offer(Base):
    __tablename__ = "offers"
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"))
    driver_id = Column(Integer, ForeignKey("users.id"))
    driver_price = Column(Float)
    arrival_time = Column(String)
    status = Column(String, default="pending")

Base.metadata.create_all(bind=engine)


def get_password_hash(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))

class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, list[WebSocket]] = {}
        self.driver_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket, user_id: str, role: str):
        if user_id not in self.active_connections:
            self.active_connections[user_id] = []
        self.active_connections[user_id].append(websocket)
        if role == "driver":
            self.driver_connections.append(websocket)

    def disconnect(self, websocket: WebSocket, user_id: str, role: str):
        if user_id in self.active_connections:
            if websocket in self.active_connections[user_id]:
                self.active_connections[user_id].remove(websocket)
        if role == "driver" and websocket in self.driver_connections:
            self.driver_connections.remove(websocket)

    async def send_to_user(self, user_id: str, message: dict):
        if user_id in self.active_connections:
            for connection in self.active_connections[user_id]:
                try:
                    await connection.send_json(message)
                except Exception:
                    pass

    async def send_to_all_drivers(self, message: dict):
        for connection in self.driver_connections:
            try:
                await connection.send_json(message)
            except Exception:
                pass

manager = ConnectionManager()
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from starlette.middleware.base import BaseHTTPMiddleware

app = FastAPI()

class NoCacheHTMLMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
        if path == "/" or path.endswith(".html"):
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response

app.add_middleware(NoCacheHTMLMiddleware)

if not os.path.exists("static"):
    os.makedirs("static")
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
def read_root():
    return FileResponse("static/index.html")

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):

    await websocket.accept()
    
    user_id = None
    role = None
    db = SessionLocal()
    
    try:
        raw_data = await websocket.receive_text()
        auth_data = json.loads(raw_data)
        msg_type = auth_data.get("type")
        
        if msg_type == "register":
            username = auth_data.get("username")
            password = auth_data.get("password")
            role_reg = auth_data.get("role")
            
            if role_reg not in ["passenger", "driver"]:
                await websocket.send_json({"type": "error", "message": "Недопустимая роль"})
                return
            
            if db.query(User).filter(User.username == username).first():
                await websocket.send_json({"type": "error", "message": "Пользователь уже существует"})
                return
            
            user = User(username=username, hashed_password=get_password_hash(password), role=role_reg)
            db.add(user)
            db.commit()
            db.refresh(user)
            await websocket.send_json({"type": "register_success", "message": "Регистрация успешна"})
            return
        
        elif msg_type == "login":
            username = auth_data.get("username")
            password = auth_data.get("password")
            
            user = db.query(User).filter(User.username == username).first()
            if not user or not verify_password(password, user.hashed_password):
                await websocket.send_json({"type": "error", "message": "Неверное имя пользователя или пароль"})
                await websocket.close()
                return
                    
            user_id = str(user.id)
            role = user.role
            await manager.connect(websocket, user_id, role)
            await websocket.send_json({"type": "login_success", "role": role, "username": user.username})
        else:
            await websocket.send_json({"type": "error", "message": "Неизвестный тип сообщения"})
            return


        while True:
            raw_data = await websocket.receive_text()
            data = json.loads(raw_data)
            msg_type = data.get("type")
            
            if msg_type == "create_order" and role == "passenger":
                order = Order(
                    passenger_id=int(user_id),
                    pickup=data.get("pickup"),
                    dropoff=data.get("dropoff"),
                    price=float(data.get("price")),
                    status="open"
                )
                db.add(order)
                db.commit()
                db.refresh(order)
                
                await manager.send_to_all_drivers({
                    "type": "new_order",
                    "order": {"id": order.id, "pickup": order.pickup, "dropoff": order.dropoff, "price": order.price}
                })
                await websocket.send_json({"type": "order_created", "order_id": order.id})
            
            elif msg_type == "get_my_orders" and role == "passenger":
                orders = db.query(Order).filter(Order.passenger_id == int(user_id)).all()
                result = []
                for order in orders:
                    offers = db.query(Offer).filter(Offer.order_id == order.id).all()
                    result.append({
                        "id": order.id, "pickup": order.pickup, "dropoff": order.dropoff,
                        "price": order.price, "status": order.status,
                        "offers": [{"id": o.id, "driver_id": o.driver_id, "driver_price": o.driver_price, "arrival_time": o.arrival_time, "status": o.status} for o in offers]
                    })
                await websocket.send_json({"type": "my_orders", "orders": result})
            
            elif msg_type == "get_available_orders" and role == "driver":
                orders = db.query(Order).filter(Order.status == "open").all()
                driver_id = int(user_id)
                result = []
                for o in orders:
                    existing_offer = db.query(Offer).filter(Offer.order_id == o.id, Offer.driver_id == driver_id).first()
                    if not existing_offer:
                        result.append({"id": o.id, "pickup": o.pickup, "dropoff": o.dropoff, "price": o.price})
                await websocket.send_json({
                    "type": "available_orders",
                    "orders": result
                })
            elif msg_type == "get_my_offers" and role == "driver":
                offers = db.query(Offer).filter(Offer.driver_id == int(user_id)).all()
                result = []
                for offer in offers:
                    order = db.query(Order).filter(Order.id == offer.order_id).first()
                    if order:
                        result.append({
                            "offer": {"id": offer.id, "driver_price": offer.driver_price, "arrival_time": offer.arrival_time, "status": offer.status},
                            "order": {"id": order.id, "pickup": order.pickup, "dropoff": order.dropoff, "status": order.status}
                        })
                await websocket.send_json({"type": "my_offers", "offers": result})
            
            elif msg_type == "make_offer" and role == "driver":
                order_id = int(data.get("order_id"))
                order = db.query(Order).filter(Order.id == order_id).first()
                
                if not order or order.status != "open":
                    await websocket.send_json({"type": "error", "message": "Заказ недоступен"})
                    continue
                
                existing_offer = db.query(Offer).filter(Offer.order_id == order_id, Offer.driver_id == int(user_id)).first()
                if existing_offer:
                    await websocket.send_json({"type": "error", "message": "Вы уже откликнулись"})
                    continue
                
                offer = Offer(order_id=order_id, driver_id=int(user_id), driver_price=float(data.get("driver_price")), arrival_time=data.get("arrival_time"))
                db.add(offer)
                db.commit()
                
                await manager.send_to_user(str(order.passenger_id), {
                    "type": "new_offer",
                    "offer": {"id": offer.id, "order_id": order.id, "driver_price": offer.driver_price, "arrival_time": offer.arrival_time}
                })
                await websocket.send_json({"type": "offer_sent", "message": "Отклик отправлен"})
            
            elif msg_type == "accept_offer" and role == "passenger":
                order_id = int(data.get("order_id"))
                offer_id = int(data.get("offer_id"))
                
                order = db.query(Order).filter(Order.id == order_id, Order.passenger_id == int(user_id)).first()
                if not order or order.status != "open":
                    await websocket.send_json({"type": "error", "message": "Невозможно принять отклик"})
                    continue
                
                offer = db.query(Offer).filter(Offer.id == offer_id, Offer.order_id == order_id).first()
                if not offer:
                    await websocket.send_json({"type": "error", "message": "Отклик не найден"})
                    continue
                
                order.status = "accepted"
                offer.status = "accepted"
                
                other_offers = db.query(Offer).filter(Offer.order_id == order_id, Offer.id != offer_id).all()
                for other in other_offers:
                    other.status = "rejected"
                    await manager.send_to_user(str(other.driver_id), {"type": "offer_rejected", "order_id": order_id})
                
                db.commit()
                
                await manager.send_to_user(str(offer.driver_id), {"type": "offer_accepted", "order_id": order_id, "pickup": order.pickup, "dropoff": order.dropoff})
                await manager.send_to_all_drivers({"type": "order_closed", "order_id": order_id})
                await websocket.send_json({"type": "offer_accepted", "message": "Отклик принят"})
            
            elif msg_type == "cancel_order" and role == "passenger":
                order_id = int(data.get("order_id"))
                order = db.query(Order).filter(Order.id == order_id, Order.passenger_id == int(user_id)).first()
                
                if not order or order.status != "open":
                    await websocket.send_json({"type": "error", "message": "Невозможно отменить заказ"})
                    continue
                
                order.status = "cancelled"
                db.commit()
                await manager.send_to_all_drivers({"type": "order_closed", "order_id": order_id})
                await websocket.send_json({"type": "order_cancelled", "message": "Заказ отменен"})
            
            elif msg_type == "complete_order" and role == "driver":
                order_id = int(data.get("order_id"))
                order = db.query(Order).filter(Order.id == order_id).first()
                
                if not order:
                    await websocket.send_json({"type": "error", "message": "Заказ не найден"})
                    continue
                
                offer = db.query(Offer).filter(Offer.order_id == order_id, Offer.driver_id == int(user_id), Offer.status == "accepted").first()
                if not offer:
                    await websocket.send_json({"type": "error", "message": "Вы не можете завершить этот заказ"})
                    continue
                
                order.status = "completed"
                db.commit()
                await manager.send_to_user(str(order.passenger_id), {"type": "order_completed", "order_id": order_id})
                await websocket.send_json({"type": "order_completed", "message": "Поездка завершена"})
            
            else:
                await websocket.send_json({"type": "error", "message": "Неизвестная команда или недостаточно прав"})
    
    except WebSocketDisconnect:
        if user_id and role:
            manager.disconnect(websocket, user_id, role)
    except Exception as e:
        if user_id and role:
            manager.disconnect(websocket, user_id, role)
        try:
            await websocket.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        db.close()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)