# Build from the repository root: docker build -f backend/Dockerfile .
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv
WORKDIR /srv/backend
ENV UV_COMPILE_BYTECODE=1 HF_HOME=/srv/models PATH="/srv/backend/.venv/bin:$PATH"
COPY backend/pyproject.toml backend/uv.lock ./
# The PyPI build of torch pulls in gigabytes of CUDA libraries, so take the CPU build instead.
RUN uv venv && uv export --frozen --no-dev --no-emit-project --prune torch -o /tmp/deps.txt \
 && uv pip install -r /tmp/deps.txt \
 && uv pip install "torch>=2.6" --index-url https://download.pytorch.org/whl/cpu
# Bake the models in so a cold start does not download them.
RUN python -c "from sentence_transformers import CrossEncoder, SentenceTransformer; \
SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2'); \
CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')"
COPY backend/app app
COPY datasets /srv/datasets
RUN useradd --create-home app && mkdir data && chown app data && chown -R app /srv/models
USER app
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
