FROM mirror.gcr.io/library/python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1
RUN pip install --no-cache-dir numpy pillow websocket-client jsonschema redis
WORKDIR /workspace
ENTRYPOINT ["python", "/workspace/server/harness_worker.py"]