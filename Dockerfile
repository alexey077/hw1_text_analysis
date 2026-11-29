FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements.lock .

RUN pip install --no-cache-dir -r requirements.lock

COPY main.py .
COPY law_aliases.json .
COPY lawlinks ./lawlinks
COPY webui ./webui
COPY benchmarks ./benchmarks
COPY data/courts ./data/courts

EXPOSE 8978

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8978", "--no-access-log"]
