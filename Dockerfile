FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements-postgres.txt ./
RUN python -m pip install --no-cache-dir -r requirements-postgres.txt
COPY drill.py databases.py report.py report.html ./
COPY releases/ releases/
COPY tests/ tests/
RUN mkdir reports && chown 10001:10001 reports
USER 10001:10001
ENTRYPOINT ["python", "drill.py"]
CMD ["demo"]
