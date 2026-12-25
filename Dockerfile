FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 REIMBURSE_DATA=/data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements.txt \
    && useradd --uid 10002 --create-home reimburse \
    && mkdir /data && chown 10002:10002 /data
COPY app ./app
USER 10002:10002
EXPOSE 8094
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/sehat' % (os.environ.get('REIMBURSE_PORT') or 8090), timeout=3)" || exit 1
CMD ["python", "-m", "app.main"]
