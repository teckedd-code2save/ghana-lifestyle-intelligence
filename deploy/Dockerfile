FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/home/app FASTEMBED_CACHE_PATH=/home/app/models
RUN useradd -m -u 1000 app && apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /home/app
COPY pyproject.toml README.md ./
COPY src ./src
COPY deploy/serve.py ./
RUN pip install --no-cache-dir '.[validation]'
USER app
RUN python -c "from lifestyle_intelligence.semantic import FastEmbedProvider; FastEmbedProvider()"
ENV HF_HUB_OFFLINE=1
EXPOSE 7860
CMD ["python","serve.py"]
