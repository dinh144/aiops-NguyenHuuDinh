#!/usr/bin/env python3
"""
Load injection script for Cloudflare 2019 regex outage reproduction.
Simulates the attack traffic that triggers catastrophic backtracking.
"""

import asyncio
import aiohttp
import time
import random
import json
import sys
from datetime import datetime, timezone
from typing import List, Dict, Any


async def inject_normal_traffic(session: aiohttp.ClientSession, base_url: str, duration: int, rate: float) -> List[Dict]:
    """Inject normal traffic at specified rate (requests/second)."""
    results = []
    end_time = time.time() + duration
    
    while time.time() < end_time:
        try:
            # Normal requests with legitimate paths
            path = f"/api/users/{random.randint(1, 1000)}"
            start = time.perf_counter()
            async with session.get(f"{base_url}{path}") as resp:
                await resp.text()
                latency = time.perf_counter() - start
                results.append({
                    "ts": datetime.now(timezone.utc).isoformat(),
                    "type": "normal",
                    "path": path,
                    "status": resp.status,
                    "latency_ms": latency * 1000
                })
        except Exception as e:
            results.append({
                "ts": datetime.now(timezone.utc).isoformat(),
                "type": "normal",
                "error": str(e)
            })
        
        # Sleep to maintain rate
        await asyncio.sleep(1.0 / rate)
    
    return results


async def inject_attack_traffic(session: aiohttp.ClientSession, base_url: str, duration: int, rate: float) -> List[Dict]:
    """Inject attack traffic with strings that trigger regex backtracking."""
    results = []
    end_time = time.time() + duration
    
    # Evil strings that cause catastrophic backtracking (no '=' character)
    evil_strings = [
        "x" * 50,
        "a" * 100,
        "test" * 25,
        "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
        "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
    ]
    
    while time.time() < end_time:
        try:
            # Attack requests - these trigger the evil regex
            evil_param = random.choice(evil_strings)
            path = f"/api/users/{evil_param}"
            start = time.perf_counter()
            async with session.get(f"{base_url}{path}") as resp:
                await resp.text()
                latency = time.perf_counter() - start
                results.append({
                    "ts": datetime.now(timezone.utc).isoformat(),
                    "type": "attack",
                    "path": path,
                    "status": resp.status,
                    "latency_ms": latency * 1000,
                    "evil_string_length": len(evil_param)
                })
        except Exception as e:
            results.append({
                "ts": datetime.now(timezone.utc).isoformat(),
                "type": "attack",
                "error": str(e)
            })
        
        await asyncio.sleep(1.0 / rate)
    
    return results


async def inject_mixed_traffic(session: aiohttp.ClientSession, base_url: str, duration: int) -> List[Dict]:
    """Inject mixed normal + attack traffic."""
    results = []
    phase_duration = duration // 3
    end_time = time.time() + duration
    
    # Phase 1: Normal traffic
    print(f"Phase 1: Normal traffic for {phase_duration}s")
    results.extend(await inject_normal_traffic(session, base_url, phase_duration, rate=5.0))
    
    # Phase 2: Attack traffic (the outage trigger)
    print(f"Phase 2: Attack traffic for {phase_duration}s")
    results.extend(await inject_attack_traffic(session, base_url, phase_duration, rate=10.0))
    
    # Phase 3: Recovery / mixed
    print(f"Phase 3: Recovery traffic for {phase_duration}s")
    results.extend(await inject_normal_traffic(session, base_url, phase_duration, rate=3.0))
    
    return results


async def main():
    base_url = "http://localhost:8080"
    duration = 180  # 3 minutes
    
    # Wait for service to be ready
    print("Waiting for service to be ready...")
    async with aiohttp.ClientSession() as session:
        for _ in range(30):
            try:
                async with session.get(f"{base_url}/health") as resp:
                    if resp.status == 200:
                        print("Service is ready!")
                        break
            except:
                pass
            await asyncio.sleep(1)
        else:
            print("Service not ready, exiting")
            sys.exit(1)
    
    print(f"Starting load injection for {duration} seconds...")
    start_ts = datetime.now(timezone.utc).isoformat()
    
    async with aiohttp.ClientSession() as session:
        results = await inject_mixed_traffic(session, base_url, duration)
    
    end_ts = datetime.now(timezone.utc).isoformat()
    
    # Save timeline
    timeline = {
        "start_ts": start_ts,
        "end_ts": end_ts,
        "events": results
    }
    
    with open("/home/dinh/workspace/aiops-NguyenHuuDinh/w3/d3/timeline.json", "w") as f:
        json.dump(timeline, f, indent=2)
    
    print(f"Load injection complete. {len(results)} events recorded.")
    print(f"Timeline saved to timeline.json")
    
    # Print summary
    normal = [r for r in results if r.get("type") == "normal"]
    attack = [r for r in results if r.get("type") == "attack"]
    errors = [r for r in results if "error" in r]
    
    print(f"\nSummary:")
    print(f"  Normal requests: {len(normal)}")
    print(f"  Attack requests: {len(attack)}")
    print(f"  Errors: {len(errors)}")
    if normal:
        avg_latency = sum(r.get("latency_ms", 0) for r in normal) / len(normal)
        print(f"  Avg normal latency: {avg_latency:.2f}ms")
    if attack:
        avg_latency = sum(r.get("latency_ms", 0) for r in attack) / len(attack)
        print(f"  Avg attack latency: {avg_latency:.2f}ms")


if __name__ == "__main__":
    asyncio.run(main())