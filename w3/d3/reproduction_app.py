#!/usr/bin/env python3
"""
Cloudflare 2019 Regex CPU Outage Reproduction
FastAPI app with evil regex middleware that causes catastrophic backtracking.
"""

from __future__ import annotations
import re
import time
import random
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
import uvicorn
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Cloudflare 2019 Regex Reproduction")

# Evil regex pattern that causes catastrophic backtracking
# This mimics the Cloudflare 2019 regex: .*(?:.*=.*)
# When matched against a string without '=', it backtracks exponentially
EVIL_REGEX = re.compile(r".*(?:.*=.*)")

# Track request metrics
request_count = 0
active_requests = 0
total_latency = 0.0

@app.middleware("http")
async def evil_regex_middleware(request: Request, call_next):
    """Middleware that applies evil regex to request path/query - causes CPU spike on certain inputs."""
    global request_count, active_requests, total_latency
    
    request_count += 1
    active_requests += 1
    start = time.perf_counter()
    
    # Apply evil regex to the request path and query string
    # This is the vulnerability - certain inputs cause catastrophic backtracking
    test_string = f"{request.url.path}?{request.url.query}"
    
    try:
        # This regex match can take exponential time on crafted inputs
        # e.g., "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx" (no '=' char)
        match = EVIL_REGEX.match(test_string)
        # Force evaluation
        _ = match.group(0) if match else None
    except Exception as e:
        logger.warning(f"Regex error: {e}")
    
    response = await call_next(request)
    
    latency = time.perf_counter() - start
    total_latency += latency
    active_requests -= 1
    
    # Add headers for observability
    response.headers["X-Request-Count"] = str(request_count)
    response.headers["X-Active-Requests"] = str(active_requests)
    response.headers["X-Latency-MS"] = f"{latency * 1000:.2f}"
    
    return response

@app.get("/health")
async def health():
    return {"status": "ok", "service": "cloudflare-regex-repro"}

@app.get("/metrics")
async def metrics():
    """Prometheus-style metrics endpoint."""
    return Response(
        content=f"""# HELP http_requests_total Total HTTP requests
# TYPE http_requests_total counter
http_requests_total {request_count}
# HELP http_active_requests Active HTTP requests
# TYPE http_active_requests gauge
http_active_requests {active_requests}
# HELP http_request_duration_seconds Total request latency
# TYPE http_request_duration_seconds counter
http_request_duration_seconds {total_latency}
# HELP cpu_usage_percent Simulated CPU usage (spikes during regex backtracking)
# TYPE cpu_usage_percent gauge
cpu_usage_percent {min(100, active_requests * 10 + random.uniform(0, 5))}
""",
        media_type="text/plain"
    )

@app.get("/api/users/{user_id}")
async def get_user(user_id: str, request: Request):
    """Endpoint that can trigger the evil regex with crafted user_id."""
    # Simulate some processing
    await asyncio.sleep(0.01)
    return {"user_id": user_id, "name": f"User {user_id}", "email": f"user{user_id}@example.com"}

@app.post("/api/data")
async def post_data(request: Request):
    """Endpoint that processes JSON payload - query strings can trigger regex."""
    body = await request.json()
    return {"received": True, "data": body}

import asyncio

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8080)