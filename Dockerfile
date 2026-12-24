FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 TWIGGY_DB=/app/var/twiggy.sqlite3
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 twiggy && mkdir /app/var && chown twiggy:twiggy /app/var
COPY data/ data/
COPY twiggy/ twiggy/
COPY web/ web/
USER twiggy
EXPOSE 8000
CMD ["sh", "-c", "exec python -m uvicorn twiggy.app:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
