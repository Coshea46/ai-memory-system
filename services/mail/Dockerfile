FROM python:3.12-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake
ENV CMAKE_ARGS="-DGGML_NATIVE=OFF -DGGML_CUDA=OFF -DGGML_OPENMP=ON -DLLAMA_CURL=OFF" CMAKE_BUILD_PARALLEL_LEVEL=2
WORKDIR /app
COPY pyproject.toml .
RUN mkdir -p src/mail && touch src/mail/__init__.py && python -m venv /venv \
 && /venv/bin/pip install --no-cache-dir --find-links https://download.pytorch.org/whl/cpu/torch/ '.[worker]' \
 && /venv/bin/pip check
COPY src ./src
RUN /venv/bin/pip install --no-cache-dir --force-reinstall --no-deps .

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/* \
 && install -d -m 700 -o 1000 -g 1000 /data /grants
COPY --from=build /venv /venv
ENV PATH=/venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp \
    OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
USER 1000:1000
CMD ["uvicorn","mail.app:create_app","--factory","--host","0.0.0.0","--port","8000","--no-access-log"]
