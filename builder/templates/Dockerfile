# Task image: copy to datasets/<dataset>/<task_id>/environment/Dockerfile, with the starting repo in environment/workdir/.
FROM python:3.12-slim
RUN pip install pytest
WORKDIR /app
COPY workdir/ /app/
