"""FastAPI application, REST adapter, streaming chat and order events."""
import asyncio
from collections import defaultdict, deque
from contextlib import asynccontextmanager
import json
import os
import time
from fastapi import FastAPI, Request, Depends
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.routing import Route
from starlette.concurrency import run_in_threadpool
from . import models as m, store as db, commerce as shop, protocol

endpoint = protocol.Endpoint()

@asynccontextmanager
async def lifespan(app):
    db.init()
    async with endpoint.manager.run():
        yield

app = FastAPI(title="Twiggy Commerce",version="1.0.0",lifespan=lifespan)
app.router.routes.append(Route("/mcp",endpoint,methods=["GET","POST","DELETE"]))
attempts = defaultdict(deque)

@app.middleware("http")
async def security(req:Request, call_next):
    origin = req.headers.get("origin","")
    allowed = {x for x in os.getenv("TWIGGY_ORIGINS","").split(",") if x}
    if origin and origin not in allowed and origin not in {"https://"+req.headers.get("host",""),"http://"+req.headers.get("host","")}:
        return JSONResponse({"message":"Origin not allowed."},403)
    length = req.headers.get("content-length","0")
    if not length.isdigit() or int(length)>65536:
        return JSONResponse({"message":"Request too large."},413)
    if req.url.path in ["/api/auth/login","/api/auth/signup","/api/eval/token"]:
        key = (req.client.host if req.client else "local",req.url.path)
        q = attempts[key]
        while q and q[0] < time.monotonic()-60:
            q.popleft()
        if len(q)>=(180 if key[1].endswith("token") else 18):
            return JSONResponse({"message":"Try again in a minute."},429)
        q.append(time.monotonic())
    res = await call_next(req)
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Referrer-Policy"] = "no-referrer"
    if req.url.path.startswith(("/api","/mcp")):
        res.headers["Cache-Control"] = "no-store"
    if req.url.path in ("/","/index.html"):
        res.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    return res

@app.exception_handler(db.Problem)
async def problem(req,e):
    return JSONResponse(e.body,status_code=e.status)

@app.exception_handler(RequestValidationError)
async def validation(req,e):
    return JSONResponse(dict(code="INVALID_INPUT",message="Check "+", ".join(str(x["loc"][-1]) for x in e.errors())+"."),422)

def user(req:Request):
    return db.identify(protocol.bearer(req))

@app.get("/health")
def health():
    with db.connect() as c:
        return dict(status="ok",restaurants=c.execute("SELECT count(*) FROM restaurants").fetchone()[0],
                    dishes=c.execute("SELECT count(*) FROM dishes").fetchone()[0],tools=len(shop.TOOLS))

@app.post("/api/eval/token")
def evaluation(profile:m.Profile):
    return db.account(profile)

@app.post("/api/auth/signup")
def signup(data:m.Signup):
    return db.account(data.profile,data)

@app.post("/api/auth/login")
def login(data:m.Login):
    return db.account(login=data)

@app.post("/api/auth/logout")
def logout(req:Request,uid=Depends(user)):
    with db.connect(True) as c:
        c.execute("DELETE FROM sessions WHERE hash=? AND uid=?",(db.digest(protocol.bearer(req)),uid))
    return {"ok":True}

@app.get("/api/profile")
def profile(uid=Depends(user)):
    return shop.run(uid,"get_profile",{})

@app.put("/api/profile")
def save(data:m.Profile,uid=Depends(user)):
    return db.update_profile(uid,data)

@app.get("/api/cart")
def cart(uid=Depends(user)):
    return shop.run(uid,"view_cart",{})

@app.get("/api/orders")
def orders(uid=Depends(user)):
    return shop.run(uid,"get_order_history",{})

@app.get("/api/orders/{order_id}")
def order(order_id:str,uid=Depends(user)):
    return shop.run(uid,"track_order",dict(order_id=order_id))

@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(restaurant_id:m.RestID,uid=Depends(user)):
    return shop.run(uid,"get_menu",dict(restaurant_id=restaurant_id))

def expose(name,path):
    args,output,doc = shop.TOOLS[name]
    def action(data:args,uid=Depends(user)):
        return shop.run(uid,name,data.model_dump())
    app.post("/api/"+path,name=name,description=doc,response_model=output)(action)

for name,path in {
    "search_restaurants":"restaurants/search","get_menu":"menu","add_to_cart":"cart/add",
    "update_cart_item":"cart/update","clear_cart":"cart/clear","preview_order":"orders/preview",
    "place_order":"orders","cancel_order":"orders/cancel","reorder":"orders/reorder"
}.items():
    expose(name,path)

def event(kind,payload):
    return "event: "+kind+"\ndata: "+json.dumps(payload,ensure_ascii=False)+"\n\n"

def stream(source):
    return StreamingResponse(source,media_type="text/event-stream",headers={"X-Accel-Buffering":"no","Cache-Control":"no-store"})

@app.get("/api/orders/{order_id}/events")
async def follow(order_id:m.Short,uid=Depends(user)):
    args = {"order_id":order_id}
    first = await run_in_threadpool(shop.run,uid,"track_order",args)
    async def events():
        previous,current,ticks = None,first,0
        while True:
            if current["status"]!=previous:
                yield event("order",current)
                previous = current["status"]
            if previous in ("CANCELLED","DELIVERED"):
                break
            await asyncio.sleep(1)
            ticks+=1
            if ticks%10==0:
                yield ": keepalive\n\n"
            current = await run_in_threadpool(shop.run,uid,"track_order",args)
    return stream(events())

@app.post("/api/chat")
async def chat(req:Request,data:m.Chat,uid=Depends(user)):
    from .agent import conversation
    return stream(conversation(app,uid,protocol.bearer(req),data.message,event))

@app.post("/api/group")
def share(uid=Depends(user)):
    with db.connect(True) as c:
        if not c.execute("SELECT 1 FROM cart WHERE uid=?",(uid,)).fetchone():
            raise db.Problem("EMPTY","Pick the first dish to choose a kitchen.")
        invite,expires = db.secret(),int(db.now())+1800
        c.execute("INSERT OR REPLACE INTO invites VALUES(?,?,?)",(db.digest(invite),uid,expires))
        return {"invite":invite,"expires_at":expires}

@app.delete("/api/group")
def revoke(uid=Depends(user)):
    with db.connect(True) as c:
        c.execute("DELETE FROM invites WHERE uid=?",(uid,))
    return {"ok":True}

def group_owner(c,key):
    row = c.execute("SELECT uid FROM invites WHERE hash=? AND expires>?",(db.digest(key),db.now())).fetchone()
    if not row:
        raise db.Problem("EXPIRED","This group link has expired.",404)
    return row[0]

@app.get("/api/group/{key}")
def group(key:str,uid=Depends(user)):
    with db.connect() as c:
        host = group_owner(c,key)
        p,friend = db.profile_of(c,host),db.profile_of(c,uid)
        value = shop.cart(c,host,p)
        a = m.Menu(restaurant_id=value["restaurant"]["id"])
        rules = shop.combine(friend,m.Rules.model_validate(value["limits"]))
        return shop.menu(c,p,a,rules)

@app.post("/api/group/{key}")
def contribute(key:str,data:m.Add,uid=Depends(user)):
    with db.connect(True) as c:
        host = group_owner(c,key)
        p,friend = db.profile_of(c,host),db.profile_of(c,uid)
        row = shop.dish(c,data.dish_id)
        d = shop.describe(row,shop.kitchen(c,p,row["restaurant_id"]),shop.combine(friend),data.quantity)
        if not d["safe_for_you"]:
            raise db.Problem("BLOCKED","This choice conflicts with your profile.")
        shop.change(c,host,p,m.Add(dish_id=data.dish_id,quantity=data.quantity))
    return {"added":data.dish_id}

app.mount("/",StaticFiles(directory=db.ROOT/"web",html=True),name="genie")
