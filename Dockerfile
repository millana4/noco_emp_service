FROM python:3.12-slim

# Не буферизовать stdout/stderr, не плодить .pyc
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

WORKDIR /noco_emp_service

# Зависимости отдельным слоем — для кэша при пересборках
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Код приложения
COPY app/ ./app/

# Папка для логов (на случай если volume не примонтирован)
RUN mkdir -p /noco_emp_service/logs

CMD ["python", "-m", "app.main"]