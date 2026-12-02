FROM python:3.12-slim
WORKDIR /app
COPY healthpilot7/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY healthpilot7/portal.py healthpilot7/discharge.py /app/healthpilot7/
COPY healthpilot2/hospital.py healthpilot2/discharge_reader.py /app/healthpilot2/
COPY healthpilot3/portal.css /app/healthpilot3/
USER 65532:65532
CMD ["sh", "-c", "exec python -m uvicorn healthpilot7.portal:create_app --factory --host 0.0.0.0 --port \"${PORT:-8080}\" --no-access-log"]
