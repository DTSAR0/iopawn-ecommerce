FROM python:3.12-slim
WORKDIR /service
COPY pyproject.toml ./
COPY app ./app
COPY scripts ./scripts
COPY datasets ./datasets
RUN pip install --no-cache-dir .
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import os, urllib.request; urllib.request.urlopen('http://localhost:' + os.getenv('AI_SERVICE_PORT', '8000') + '/api/v1/health', timeout=3)"
CMD ["python", "-m", "app"]
