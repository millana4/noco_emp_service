import asyncio
import logging
from . import custom_logging
from .sync_pivot_1c import start_sync_scheduler
from .sync_1c_buffer import run_daily_buffer_sync


async def main():
    # Инициализация логирования
    custom_logging.setup_logging()
    logger = logging.getLogger(__name__)

    logger.info("Запуск сервиса синхронизации пользователей")

    # Запускаем планировщики в бесконечном цикле
    scheduler_tasks = [
        asyncio.create_task(start_sync_scheduler()),
        asyncio.create_task(run_daily_buffer_sync())
    ]

    # Ожидаем завершения задач (они будут работать бесконечно)
    try:
        await asyncio.gather(*scheduler_tasks)
    except KeyboardInterrupt:
        logger.info("Получен сигнал остановки")
    finally:
        for task in scheduler_tasks:
            task.cancel()
        logger.info("Планировщики остановлены")


if __name__ == "__main__":
    asyncio.run(main())