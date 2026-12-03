FROM python:3.12-slim
WORKDIR /app
COPY healthpilot7/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY healthpilot7/portal.py /app/healthpilot7/portal.py
COPY healthpilot3/portal.css /app/healthpilot3/portal.css
USER 65532:65532
CMD ["sh", "-c", "exec python -m uvicorn healthpilot7.portal:create_app --factory --host 0.0.0.0 --port \"${PORT:-8080}\" --no-access-log"]
