"""Probe an already-running deployment via the official Python SDK."""
import asyncio, sys
import httpx
from twiggy.protocol import session
async def main(url):
    async with httpx.AsyncClient(trust_env=False) as http:
        res = await http.post(url+"/api/eval/token",json=dict(city="Bengaluru",diet="veg",allergens=["peanut"],budget=500))
        res.raise_for_status()
        token = res.json()["token"]
    async with session(token,url=url+"/mcp") as client:
        tools = (await client.list_tools()).tools
        names = {t.name for t in tools}
        assert set("search_restaurants get_menu add_to_cart view_cart preview_order place_order track_order cancel_order".split()) <= names
        assert all(t.inputSchema and t.outputSchema for t in tools)
        print(len(tools),"typed MCP tools found")
        async def call(name,**kw):
            result = await client.call_tool(name,kw)
            assert not result.isError, result.content
            print(name,"OK")
            return result.structuredContent
        await call("search_restaurants",query="dosa")
        await call("get_menu",restaurant_id="R001")
        await call("add_to_cart",dish_id="D0001")
        await call("view_cart")
        proof = (await call("preview_order"))["confirmation_id"]
        order = await call("place_order",confirmation_id=proof)
        await call("track_order",order_id=order["order_id"])
        await call("cancel_order",order_id=order["order_id"])
        assert (await client.call_tool("place_order",dict(confirmation_id=proof))).isError
        print("Replay blocked")
if __name__=="__main__":
    asyncio.run(main(sys.argv[1].rstrip("/") if len(sys.argv)>1 else "http://127.0.0.1:8000"))
