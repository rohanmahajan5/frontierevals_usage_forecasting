FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tk && rm -rf /var/lib/apt/lists/*
RUN python3 -m pip install -q pytest==9.2.0 customtkinter==6.0.0 Pillow==13.0.0
WORKDIR /app
COPY workdir/ /app/
