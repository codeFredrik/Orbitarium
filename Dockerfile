FROM node:20-alpine AS node-stage
WORKDIR /app
COPY frontend/ ./frontend/
WORKDIR /app/frontend
RUN npm ci && npm run build

FROM python:3.11-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/home/user/.cache/huggingface \
    PORT=7860 \
    HOST=0.0.0.0

# Install system dependencies (build-essential, git, git-lfs, curl)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    git \
    git-lfs \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user with UID 1000 for Hugging Face Spaces
RUN useradd -m -u 1000 user
WORKDIR /home/user/app

# Copy dependency requirements
COPY --chown=user:user requirements.txt .

# Install Python dependencies as root to system
RUN pip install --no-cache-dir -r requirements.txt

# Pre-download embedding and reranker models at Docker build time
# to guarantee instant zero-network container startup
RUN python -c "from sentence_transformers import SentenceTransformer, CrossEncoder; \
    SentenceTransformer('BAAI/bge-base-en-v1.5', device='cpu'); \
    CrossEncoder('BAAI/bge-reranker-base', device='cpu');"

# Copy application source code, configuration, static assets, and prebuilt data indexes
COPY --chown=user:user app/ app/
COPY --chown=user:user static/ static/
COPY --chown=user:user config/ config/
COPY --chown=user:user data/ data/
COPY --from=node-stage /app/frontend/dist ./frontend/dist

# Switch to non-root user
USER user

# Expose Space port
EXPOSE 7860

# Launch FastAPI with Uvicorn
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860", "--workers", "1"]
