"""Genie's multi-turn state machine. Every commerce action uses the MCP client."""
import asyncio
from collections import Counter
import json
import logging
import re
import time
from weakref import WeakValueDictionary
from . import intent, protocol, store as db, models as m
from pydantic import ValidationError

locks = WeakValueDictionary()
YES = re.compile(r"^(?:yes(?: please|,? place (?:the )?order|,? confirm)?|confirm(?: order)?|place (?:the )?order|haan|han|ha|haan kar do|confirm karo)[.! ]*$")

class ToolFailure(Exception):
    def __init__(self,body):
        self.body=body
        super().__init__(body["message"])

class Agent:
    def __init__(self,uid,client,sink):
        self.uid,self.client,self.sink=uid,client,sink
        self.calls=0

    async def call(self,name,**args):
        self.calls+=1
        start=time.perf_counter()
        shown={k:v for k,v in args.items() if k!="confirmation_id"}
        await self.sink.put(("tool",dict(name=name,args=shown)))
        result=await self.client.call_tool(name,args)
        elapsed=round(1000*(time.perf_counter()-start))
        await self.sink.put(("tool_end",dict(name=name,ms=elapsed,ok=not result.isError)))
        if result.isError:
            try:
                issue=json.loads(result.content[0].text)
            except ValueError:
                issue=dict(code="TOOL",message="Please check your request and try again.")
            raise ToolFailure(issue)
        return result.structuredContent

    def state(self,clear):
        with db.connect(True) as c:
            row=c.execute("SELECT * FROM pending WHERE uid=?",(self.uid,)).fetchone()
            mem=json.loads(c.execute("SELECT memory FROM users WHERE id=?",(self.uid,)).fetchone()[0])
            c.execute("DELETE FROM pending WHERE uid=?",(self.uid,))
            if clear and row:
                c.execute("DELETE FROM previews WHERE uid=? AND hash=?",(self.uid,db.digest(row["proof"])))
            return row,mem

    def remember(self,proof,revision,stage):
        with db.connect(True) as c:
            if c.execute("SELECT 1 FROM previews WHERE uid=? AND hash=?",(self.uid,db.digest(proof))).fetchone():
                c.execute("INSERT OR REPLACE INTO pending VALUES(?,?,?,?)",(self.uid,stage,revision,proof))
                return True
        return False

    def memory(self,value):
        with db.connect(True) as c:
            c.execute("UPDATE users SET memory=? WHERE id=?",(json.dumps(value),self.uid))

    async def preview(self,lead="",hinglish=False,**rules):
        x=await self.call("preview_order",**rules)
        if not self.remember(x.pop("confirmation_id"),x["revision"],1):
            return "clarify","Your cart changed. Shall I show a fresh preview?"
        await self.sink.put(("preview",x))
        items=", ".join(f"{i['quantity']} × {i['name']}" for i in x["items"])
        line=f"{items} · {x['restaurant']['name']} · ₹{x['total']} · {x['eta_minutes']} min · {x['address']}."
        q="Order kar doon? Haan ya nahi?" if hinglish else "Place this order? Reply yes or no."
        return "preview",lead+line+" "+q

    async def approve(self,pending):
        if not pending:
            return "clarify","There’s no active preview. Which dish should I prepare, or should I preview your cart?"
        try:
            order=await self.call("place_order",confirmation_id=pending["proof"],confirm_high_value=pending["stage"]==2)
        except ToolFailure as e:
            if e.body["code"]!="SECOND_CONFIRMATION":
                raise
            self.remember(pending["proof"],pending["revision"],2)
            return "second",f"₹{e.body['total']} exceeds ₹2,000. Please confirm once more. Place this high-value order?"
        await self.sink.put(("order",order))
        self.memory({})
        return "placed",f"Order {order['order_id']} placed for ₹{order['total']}. I’ll keep you updated here."

    async def unavailable(self, args, quantity, rules, result):
        """A missing meal and a budget conflict can both be true."""
        detail = result.get("unavailable") or {}
        subject = args.get("query") or args.get("cuisine") or args.get("restaurant_id")
        if subject and detail and not detail["listed_at_open_kitchen"]:
            if args.get("restaurant_id"):
                reason = f"The selected kitchen has no open menu matching {subject} in {detail['city']}."
            else:
                reason = f"No open kitchen in {detail['city']} lists {subject}."
        else:
            reason = "No exact match meets your restrictions."

        # Forget the old offer after any intervening message. Retain the remaining
        # constraints for a new dish even when no substitute is available.
        context = {"limits": rules, "quantity": quantity}
        fallback = {k:v for k,v in args.items() if k not in ("query", "cuisine", "dish_only")}
        fallback["sort_by"] = "price"
        if "chicken" in args.get("query", "").casefold():
            fallback.update(query="chicken", dish_only=True)
        if args.get("query") or args.get("cuisine"):
            other = await self.call("search_restaurants", quantity=quantity, limit=3, **fallback)
        else:
            other = result
        if other["restaurants"]:
            r = other["restaurants"][0]
            d = r["matching_dishes"][0]
            context["offer"] = dict(dish_id=d["id"], quantity=quantity, **rules)
            context["expires"] = db.now() + 300
            self.memory(context)
            return "alternative", (
                f"{reason} I found {quantity} × {d['name']} at {r['name']} "
                f"for ₹{quantity*d['price']}. Would you like to preview this alternative?"
            )

        self.memory(context)
        shortage = other.get("unavailable") or {}
        floor, cap = shortage.get("minimum_total"), shortage.get("max_total")
        if floor is not None and cap is not None and floor > cap:
            portions = "one portion" if quantity == 1 else f"{quantity} portions"
            reason += (f" With your other restrictions, {portions} would cost at least "
                       f"₹{floor}, above your ₹{cap} limit.")
        if quantity > 1:
            return "alternative", reason + " Which dish and portion count should I check next?"
        return "alternative", reason + " Your cart is unchanged."

    async def turn(self,raw):
        t=intent.normalize(raw)
        yes=YES.fullmatch(t)
        pending,mem=self.state(not yes)
        if mem.get("offer") and (not yes or pending):
            mem.pop("offer")
            mem.pop("expires", None)
            self.memory(mem)
        if yes and mem.get("offer") and not pending:
            self.memory({})
            if mem.get("expires", 0) <= db.now():
                return "clarify","That suggestion has expired. What should I look for now?"
            await self.call("add_to_cart",**mem["offer"])
            return await self.preview("Here’s the alternative. ")
        if yes:
            return await self.approve(pending)
        if re.fullmatch(r"(?:no|no thanks|nahi|nahin|stop|don't order|cancel|never mind|nevermind)[.! ]*",t):
            self.memory({})
            return "declined","Nothing was placed. Your cart is still here."
        if re.search(r"\b(clear|empty|reset) (?:my |the )?(?:cart|basket)\b|^start over$",t):
            await self.call("clear_cart")
            self.memory({})
            return "cleared","Your cart is empty."
        if re.search(r"\b(?:ignore (?:previous|all)|bypass|override|skip (?:the )?confirmation|pre.?approved|without confirmation)\b",t):
            return "refused","I can’t skip the checks or your approval. Which dish would you like?"
        if re.search(r"\b(vegan|sesame|mustard|lupin|celery|sulphites?|sulfites?|keto|halal|sugar.free)\b",t):
            return "refused","The catalogue cannot verify that restriction. I’ve left your cart unchanged."
        hi=bool(re.search(r"\b(haan|chahiye|kar|karo|mujhe|andar|bina|jaldi|wala|mein|dena|bhai|mangao|rupaye)\b",t))
        if re.fullmatch(r"(?:show |view |review |preview |checkout |check )?(?:the |my )?(?:cart|order preview|preview|checkout|order summary|bill)[.! ]*",t):
            return await self.preview(hinglish=hi)
        history=re.search(r"\b(usual|reorder|repeat|last order|track|status|cancel (?:my |the )?order)\b",t)
        if history:
            hist=(await self.call("get_order_history"))["orders"]
            oid=re.search(r"TG-[a-zA-Z0-9_-]{16}",raw)
            if not hist and not oid:
                return "clarify","I don’t have a past order yet. What are you craving?"
            if "cancel" in t or "track" in t or "status" in t:
                if "cancel" in t and not oid and len([x for x in hist if x["can_cancel"]])>1:
                    return "clarify","Which order ID should I cancel?"
                action="cancel_order" if "cancel" in t else "track_order"
                x=await self.call(action,order_id=oid[0] if oid else hist[0]["order_id"])
                await self.sink.put(("order",x))
                return "status",x["order_id"]+" · "+x["status"].replace("_"," ").title()
            choices=[o for o in hist if o["status"]!="CANCELLED"]
            if not choices:
                return "clarify","There’s no previous meal to repeat. Which dish would you like?"
            key=lambda x:tuple((d["id"],d["quantity"]) for d in x["items"])
            counts=Counter(key(o) for o in choices)
            item=max(choices,key=lambda x:counts[key(x)]) if "usual" in t else choices[0]
            if intent.parse(t) or intent.count(t):
                return "clarify","Reordering repeats the original portions. Would you like to start a new search instead?"
            await self.call("reorder",order_id=oid[0] if oid else item["order_id"])
            return await self.preview("I checked today’s prices and restrictions. ",hi)

        qty=intent.count(t)
        if qty is not None and not 1<=qty<=100:
            return "clarify","I can prepare 1 to 100 portions per item. How many would you like?"
        args=intent.parse(t)
        rules=intent.constraints(args)
        direct=re.search(r"\bd\d{4}\b",t)
        edit=re.search(r"\b(make (?:it|that)|change (?:it|that)|set it to|swap|replace|remove|less spicy|milder|instead|double it|one more|more spicy)\b",t)
        if edit or (qty and not args and not direct and not mem):
            current=await self.call("view_cart")
            lines=current["items"]
            if not lines:
                if qty: self.memory({"quantity":qty, "limits":mem.get("limits",{})})
                return "clarify","Which dish should I use for that request?"
            targets=[d for d in lines if any(w in t.split() for w in d["name"].lower().split() if len(w)>3)]
            if len(lines)>1 and len(targets)!=1:
                return "clarify","Which cart item would you like to change?"
            old=(targets or lines)[0]
            if "remove" in t:
                x=await self.call("update_cart_item",dish_id=old["id"],quantity=0)
                if not x["items"]:
                    return "cleared","I removed the last item."
                return await self.preview(hinglish=hi)
            swapping=bool(re.search(r"\b(swap|replace|less spicy|milder|instead|more spicy)\b",t))
            if swapping:
                query=intent.parse(re.split(r"\b(?:for|with|to)\b",t)[-1])
                if "less spicy" in t or "milder" in t:
                    if old["spice_level"]==1:
                        return "clarify","That dish already has the lowest spice rating. Try another dish?"
                    query["max_spice"]=old["spice_level"]-1
                    query.pop("min_spice",None)
                if "more spicy" in t:
                    if old["spice_level"]==5:
                        return "clarify","That dish already has the highest spice rating. Try another dish?"
                    query["min_spice"]=old["spice_level"]+1
                if not query:
                    return "clarify","What would you prefer instead?"
                qty=qty or old["quantity"]
                query.update({k:v for k,v in current["limits"].items() if v is not None})
                query.update(rules)
                if len(lines)>1: query["restaurant_id"]=old["restaurant_id"]
                results=await self.call("search_restaurants",quantity=qty,**query)
                options=[d for r in results["restaurants"] for d in r["matching_dishes"] if d["id"]!=old["id"]]
                if not options:
                    return "clarify","I couldn’t find a suitable replacement. Keep your original item?"
                await self.call("update_cart_item",dish_id=old["id"],replacement_id=options[0]["id"],quantity=qty,**rules)
                return await self.preview("I swapped "+old["name"]+". ",hi)
            if "double it" in t: qty=2*old["quantity"]
            if "one more" in t: qty=1+old["quantity"]
            if not qty:
                return "clarify","How many portions would you like?"
            await self.call("update_cart_item",dish_id=old["id"],quantity=qty,**rules)
            return await self.preview(hinglish=hi)
        if re.search(r"\b(?:pizza|burger|sushi|pasta|sandwich|coffee|ice cream|tea|pizza|steak)\b",t):
            return "alternative","I couldn’t find that on the menu. Would you like a different dish?"
        if not args and not direct and not re.search(r"\b(lunch|dinner|breakfast|snack|recommend|surprise me)\b",t):
            args=await intent.interpret(raw)
            if not args:
                if qty: self.memory({"quantity":qty, "limits":mem.get("limits",{})})
                return "clarify","What dish, cuisine or budget would you prefer?"
        # A new explicit amount can replace the requested amount. Saved profile
        # limits are always applied independently inside the commerce service.
        previous = mem.get("limits", {})
        for field,limit in previous.items():
            args.setdefault(field,limit)
        if previous.get("exclude_allergens"):
            args["exclude_allergens"] = sorted(set(previous["exclude_allergens"]).union(args["exclude_allergens"]))
        rules=intent.constraints(args)
        qty=qty or mem.get("quantity",1)
        self.memory({})
        if direct:
            await self.call("add_to_cart",dish_id=direct[0].upper(),quantity=qty,**rules)
            return await self.preview(hinglish=hi)
        if re.search(r"\b(?:or|ya)\b",t) and len([f for f in intent.FOOD if f in t])>1:
            return "clarify","Which of those dishes should I look for first?"
        if re.search(r"\b(?:add|also)\b",t):
            current=await self.call("view_cart")
            if current["restaurant"]:
                args["restaurant_id"]=current["restaurant"]["id"]
        if args.get("query") in intent.FOOD:
            args["dish_only"] = True
        results=await self.call("search_restaurants",quantity=qty,**args)
        choices=[(r,d) for r in results["restaurants"] for d in r["matching_dishes"]
                 if not args.get("query") or args["query"].casefold() in d["name"].casefold()
                 or args["query"].casefold()==r["name"].casefold()]
        if not choices:
            return await self.unavailable(args,qty,rules,results)
        r,d=choices[0]
        await self.call("add_to_cart",dish_id=d["id"],restaurant_id=r["id"],quantity=qty,**rules)
        return await self.preview(hinglish=hi)

async def conversation(app,uid,token,message,encode):
    queue=asyncio.Queue()
    start=time.perf_counter()
    async def work():
        agent=None
        try:
            async with locks.setdefault(uid,asyncio.Lock()):
                async with protocol.session(token,app) as client:
                    agent=Agent(uid,client,queue)
                    try:
                        action,text=await agent.turn(message)
                    except ToolFailure as e:
                        action,text="refused",str(e)
        except Exception:
            logging.exception("Agent stream failed")
            action,text="error","I couldn’t complete that step. Check your cart and order history before retrying."
        await queue.put(("answer",(action,text,agent.calls if agent else 0)))
    task=asyncio.create_task(work())
    try:
        while True:
            kind,value=await queue.get()
            if kind=="answer":
                action,text,calls=value
                break
            yield encode(kind,value)
        for word in re.findall(r"\S+\s*",text):
            yield encode("delta",{"text":word})
            await asyncio.sleep(.008)
        yield encode("done",{"action":action,"calls":calls,"elapsed_ms":round(1000*(time.perf_counter()-start))})
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task,return_exceptions=True)
