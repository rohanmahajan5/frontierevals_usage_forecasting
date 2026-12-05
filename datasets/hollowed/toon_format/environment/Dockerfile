FROM python:3.12-slim
RUN python3 -m pip install -q pytest==9.2.0 hypothesis==6.168.5 pydantic==2.14.4 attrs==26.1.0
WORKDIR /app
COPY workdir/ /app/
