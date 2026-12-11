FROM python:3.12-slim

WORKDIR /app

# 优先安装依赖利用构建缓存
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 仅复制线上运行所需的后端、模型、五表数据库与前端静态资源
COPY api/ ./api/
COPY model/ ./model/
COPY db/schema.sql db/longxi_twin.db ./db/
COPY web/ ./web/

ENV PYTHONUNBUFFERED=1
ENV PORT=8080

EXPOSE 8080

CMD ["sh", "-c", "uvicorn api.app:app --host 0.0.0.0 --port ${PORT:-8080}"]
