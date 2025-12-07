#!/usr/bin/env python3
import asyncio
import aiohttp
import time
from collections import defaultdict

# Endpoints to test
BASE_URL = "http://cdn.tsetmc.com"
ENDPOINTS = [
    "/api/Instrument/GetInstrumentOptionMarketWatch/1",
    "/api/BestLimits/44743274118027120"  # Example stock ID
]

# Configuration
INITIAL_CONCURRENCY = 10   # Start with 10 concurrent requests
MAX_CONCURRENCY = 100      # Cap at 100
STEP = 5                   # Smaller step for more precision
DURATION_PER_STEP = 5      # Run each step for 5 seconds

async def fetch(session, url):
    start = time.time()
    try:
        async with session.get(url, timeout=5) as response:
            await response.read() # Read body to complete request
            return response.status, time.time() - start
    except Exception as e:
        return str(e), time.time() - start

async def stress_test():
    print(f"Starting stress test on {BASE_URL}...")
    
    for concurrency in range(INITIAL_CONCURRENCY, MAX_CONCURRENCY + 1, STEP):
        print(f"\n--- Testing with concurrency: {concurrency} ---")
        
        results = defaultdict(int)
        latencies = []
        start_time = time.time()
        
        async with aiohttp.ClientSession() as session:
            tasks = []
            # Create a batch of tasks
            for _ in range(concurrency):
                for endpoint in ENDPOINTS:
                    url = f"{BASE_URL}{endpoint}"
                    tasks.append(fetch(session, url))
            
            # Run tasks
            responses = await asyncio.gather(*tasks)
            
            for status, latency in responses:
                results[status] += 1
                latencies.append(latency)

        duration = time.time() - start_time
        total_requests = len(responses)
        rps = total_requests / duration
        avg_latency = sum(latencies) / len(latencies) if latencies else 0

        print(f"Duration: {duration:.2f}s")
        print(f"Requests: {total_requests}")
        print(f"RPS: {rps:.2f}")
        print(f"Avg Latency: {avg_latency:.4f}s")
        print("Status Codes:")
        for status, count in results.items():
            print(f"  {status}: {count}")

        # Check for significant failure conditions (>5% failure)
        failures = sum(count for status, count in results.items() if status != 200)
        failure_rate = failures / total_requests if total_requests > 0 else 0
        
        if failure_rate > 0.05:
            print(f"!!! FAILURE RATE {failure_rate*100:.1f}% EXCEEDED 5% !!!")
            if failure_rate > 0.20:
                 print("!!! STOPPING DUE TO HIGH FAILURE RATE !!!")
                 break
        
        # simple backoff between steps
        await asyncio.sleep(1)

if __name__ == "__main__":
    asyncio.run(stress_test())

