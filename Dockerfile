# Container for the Slack pin-to-publish listener (slack_app/app.py).
# Runs in Socket Mode, so it needs only outbound internet — no ports exposed.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY slack_app ./slack_app

CMD ["python", "slack_app/app.py"]
