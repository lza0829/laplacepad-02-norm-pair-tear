FROM python:3.11-slim-bookworm
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    g++ cmake make \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
ENV 稳网目录=/workspace
ENV 求解耗时上限毫秒=20000
ENV 净安耗时上限毫秒=45000
EXPOSE 13060
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "13060"]
