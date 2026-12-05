FROM python:3.12-slim
RUN python3 -m pip install -q pytest==9.2.0 attrs==26.1.0 hypothesis==6.170.29 pydantic==2.14.4 typing-extensions==4.16.0
WORKDIR /app
COPY workdir/ /app/
