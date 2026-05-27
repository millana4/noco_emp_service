# Приложение для обработки данных в NocoDB

Команды по запуску в докере.

В терминале, из корня проекта там, где Dockerfile:

```bash
docker build -t noco_emp_service .
```

Если сборка прошла без ошибок:

```bash
docker run -d \
  --name noco_emp_service \
  --restart unless-stopped \
  --env-file .env \
  -v $(pwd)/logs:/noco_emp_service/logs \
  noco_emp_service
```