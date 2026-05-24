FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
# .env is NOT baked in — inject secrets via k8s Secret / docker-compose env_file at runtime

# Pre-download embedding model at build time
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('intfloat/multilingual-e5-large')"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
