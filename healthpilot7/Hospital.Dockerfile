FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir httpx==0.28.1
COPY healthpilot2/discharge_reader.py healthpilot2/hospital.py /app/healthpilot2/
COPY healthpilot7/discharge.py healthpilot7/hospital.py /app/healthpilot7/
USER 65532:65532
CMD ["python", "-m", "healthpilot7.hospital"]
