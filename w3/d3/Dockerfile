FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir fastapi uvicorn aiohttp

COPY reproduction_app.py .

EXPOSE 8080

CMD ["python3", "reproduction_app.py"]
