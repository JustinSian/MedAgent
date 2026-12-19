FROM python:3.11-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MED_DB=/srv/runtime/review.sqlite3
ENV LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false
COPY requirements-desk.txt ./
RUN python -m pip install --no-cache-dir -r requirements-desk.txt \
 && groupadd --system --gid 10001 medagent \
 && useradd --system --uid 10001 --gid 10001 medagent \
 && mkdir -p /srv/runtime && chown medagent:medagent /srv/runtime
COPY app/ ./app/
COPY data/med.db ./data/med.db
USER 10001:10001
EXPOSE 8096
HEALTHCHECK --interval=25s --timeout=5s --start-period=20s --retries=3 CMD ["python","-c","from urllib.request import urlopen; urlopen('http://127.0.0.1:8096/health',timeout=3).read()"]
CMD ["python","-m","uvicorn","app.desk.server:app","--host","0.0.0.0","--port","8096","--no-access-log","--workers","1"]
