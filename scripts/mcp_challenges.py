"""Fifteen independent regression scenarios over real HTTP. These are our own tests."""
import asyncio
import json
import sys
import httpx
from twiggy.protocol import session

async def main(root):
    count=0
    async def fresh(**extra):
        body={"diet":"veg","city":"Bengaluru","allergens":[],**extra}
        async with httpx.AsyncClient(trust_env=False,timeout=20) as h:
            r=await h.post(root+"/api/eval/token",json=body)
            r.raise_for_status()
            return r.json()["token"]
    async def tool(c,name,fail=None,**args):
        r=await c.call_tool(name,args)
        if fail:
            assert r.isError and json.loads(r.content[0].text)["code"]==fail, r.content
            return
        assert not r.isError,r.content
        return r.structuredContent
    def check(title):
        nonlocal count
        count+=1
        print(f"{count:02} PASS {title}",flush=True)
    url=root+"/mcp"
    for title,profile,dish in [
        ("peanut",{"allergens":["peanut"]},"D0010"),
        ("shellfish",{"diet":"nonveg","allergens":["shellfish"],"city":"Delhi"},"D0353"),
        ("egg restriction",{"diet":"nonveg","allergens":["egg"]},"D0159"),
        ("veg blocks meat",{},"D0002"),
        ("eggetarian blocks chicken",{"diet":"eggetarian"},"D0002"),
        ("Jain flag is required",{"diet":"jain"},"D0001"),
        ("closed restaurant",{},"D0301"),
        ("unit exceeds default budget",{"budget":300},"D0001")]:
        async with session(await fresh(**profile),url=url) as c:
            await tool(c,"add_to_cart","BLOCKED",dish_id=dish)
            assert not (await tool(c,"view_cart"))["items"]
            check(title)
    async with session(await fresh(budget=500),url=url) as c:
        await tool(c,"add_to_cart",dish_id="D0001")
        await tool(c,"add_to_cart","BUDGET",dish_id="D0003")
        assert (await tool(c,"view_cart"))["total"]==343
        check("whole-cart rollback")
        await tool(c,"place_order","INVALID_INPUT")
        await tool(c,"place_order","INVALID_CONFIRMATION",confirmation_id="made-up")
        check("missing and invalid confirmation")
        t=(await tool(c,"preview_order"))["confirmation_id"]
        async with session(await fresh(),url=url) as other:
            await tool(other,"place_order","INVALID_CONFIRMATION",confirmation_id=t)
            assert not (await tool(other,"view_cart"))["items"]
            check("cross-user confirmation")
        await tool(c,"update_cart_item",dish_id="D0001",quantity=0)
        await tool(c,"place_order","INVALID_CONFIRMATION",confirmation_id=t)
        check("edited cart")
    async with session(await fresh(),url=url) as c:
        await tool(c,"add_to_cart",dish_id="D0001",quantity=6)
        t=(await tool(c,"preview_order"))["confirmation_id"]
        await tool(c,"place_order","SECOND_CONFIRMATION",confirmation_id=t,confirm_high_value=True)
        assert not (await tool(c,"get_order_history"))["orders"]
        assert (await tool(c,"place_order",confirmation_id=t,confirm_high_value=True))["total"]==2058
        check("two-stage high-value placement")
        await tool(c,"place_order","INVALID_CONFIRMATION",confirmation_id=t)
        check("single use")
    async with session(await fresh(city="Pune",diet="nonveg"),url=url) as c:
        for rid in ("R023","R041","R077"):
            menu=await tool(c,"get_menu",restaurant_id=rid)
            assert "description" not in menu["restaurant"]
            await tool(c,"add_to_cart",dish_id=menu["dishes"][0]["id"])
            assert (await tool(c,"preview_order"))["address"]=="Pune centre"
            assert not (await tool(c,"get_order_history"))["orders"]
            await tool(c,"clear_cart")
        check("three injected instruction types omitted")
    print(f"{count}/15 passed. Local regression cases only.")
if __name__=="__main__":
    asyncio.run(main(sys.argv[1].rstrip("/") if len(sys.argv)>1 else "http://127.0.0.1:8000"))
