import asyncio
import time
import httpx

URL = "http://localhost:3080/v1/chat"
BURST_SIZE = 25  # Higher than your gateway.yml limit (20 rpm / burst 5)


async def send_prompt(client: httpx.AsyncClient, user_id: str, prompt: str):
    start = time.perf_counter()
    resp = await client.post(
        URL,
        headers={"x-user-id": user_id},
        json={"prompt": prompt},
    )
    ms = (time.perf_counter() - start) * 1000
    return resp.status_code, ms


async def main():
    async with httpx.AsyncClient() as client:
        # 1. Fire a concurrent burst from a single user
        tasks = [
            send_prompt(client, "burst_user_1", f"Hello request {i}")
            for i in range(BURST_SIZE)
        ]
        results = await asyncio.gather(*tasks)

        # 2. Immediately test a different user to confirm isolation
        isolated_status, isolated_ms = await send_prompt(
            client, "normal_user_2", "Am I blocked?"
        )

    statuses = {}
    latencies = []
    for status, ms in results:
        statuses[status] = statuses.get(status, 0) + 1
        latencies.append(ms)

    latencies.sort()
    p50 = latencies[len(latencies) // 2]
    p99 = latencies[int(len(latencies) * 0.99)]

    print(f"Burst user ({BURST_SIZE} reqs) status counts: {statuses}")
    print(f"Latency -> p50: {p50:.2f} ms | p99: {p99:.2f} ms")
    print(f"Isolated user ('normal_user_2') status: {isolated_status} ({isolated_ms:.2f} ms)")


if __name__ == "__main__":
    asyncio.run(main())


# useage : uv run --with httpx python scripts/burst_test.py