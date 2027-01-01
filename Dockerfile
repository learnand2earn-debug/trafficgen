# TrafficGen — Render.com / Docker deployment
# Official Playwright Python image (Ubuntu jammy base) — Chromium + system
# deps pehle se installed. (python:3.12-slim par --with-deps font packages
# ki wajah se fail hota tha: ttf-unifont/ttf-ubuntu-font-family missing.)
FROM mcr.microsoft.com/playwright/python:v1.40.0-jammy

WORKDIR /app

# Dependencies (Flask, requests, fake-useragent, PySocks, dotenv...)
# playwright image me already installed hain — pip requirement satisfy karega
COPY TrafficGen/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# App files (secrets Render env vars se aate hain — repo me nahi hain)
COPY TrafficGen/ ./

# Production settings — Render PORT env inject karta hai
ENV FLASK_DEBUG=0
ENV PORT=10000
EXPOSE 10000

# auto_start: true → server boot par traffic loop khud chalu hota hai
CMD ["python", "app.py"]
