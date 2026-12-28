FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY gait_recovery/ gait_recovery/
COPY transform/ transform/
RUN useradd --system --uid 10001 gait && mkdir -p data/raw dashboard && chown -R gait data dashboard
USER gait
ENTRYPOINT ["python", "-m", "gait_recovery"]
CMD ["all"]
