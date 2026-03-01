import redis.asyncio as redis
import asyncio


async def test():
    r = redis.from_url("redis://localhost:6379", decode_responses=True)
    await r.set("test_key", "Hello, Redis!")
    value = await r.get("test_key")
    print(value)

asyncio.run(test())
