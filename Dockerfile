FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY config.yaml ./
COPY streamlit_app.py ./
COPY .env.example ./
COPY .streamlit ./.streamlit
COPY scripts ./scripts

RUN pip install --upgrade pip && pip install .

CMD ["bash", "scripts/start_cloud.sh"]
