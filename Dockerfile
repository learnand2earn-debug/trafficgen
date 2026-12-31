# TrafficGen — Render.com / Docker deployment
# Repo root = ye folder (TrafficGen/ subfolder ke saath)
FROM python:3.12-slim

WORKDIR /app

# Dependencies pehle (layer caching)
COPY TrafficGen/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Playwright Chromium + Linux system dependencies
RUN python -m playwright install --with-deps chromium

# App files (config.json me token/proxies settings included hain)
COPY TrafficGen/ ./

# Production settings — Render PORT env use karta hai
ENV FLASK_DEBUG=0
ENV PORT=10000
EXPOSE 10000

# auto_start: true hone se traffic loop server boot par khud chalu hota hai
CMD ["python", "app.py"]
