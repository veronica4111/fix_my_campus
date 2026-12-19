FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY agent.py .
RUN useradd --uid 10003 --no-create-home agentuser
USER agentuser
ENTRYPOINT ["python", "agent.py"]