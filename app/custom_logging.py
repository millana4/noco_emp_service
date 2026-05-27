import logging
from .config import Config
from logging.handlers import RotatingFileHandler
from pathlib import Path


def setup_logging():
    """Настройка логирования для всего проекта"""
    # Создаем папку для логов
    log_dir = Path(__file__).resolve().parent.parent / "logs"
    log_dir.mkdir(exist_ok=True)

    # Основные настройки
    logger = logging.getLogger()
    logger.setLevel(Config.LOG_LEVEL)

    # Формат логов
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )

    # Файловый обработчик
    log_file = log_dir / "app.log"
    file_handler = RotatingFileHandler(
        str(log_file),
        maxBytes=20 * 1024 * 1024,
        backupCount=10,
        encoding='utf-8',
        delay=False,
    )
    file_handler.setFormatter(formatter)

    # Отключаем буферизацию: flush после каждой записи
    _orig_emit = file_handler.emit
    def _emit_and_flush(record):
        _orig_emit(record)
        try:
            file_handler.flush()
        except Exception:
            pass
    file_handler.emit = _emit_and_flush

    # Консольный обработчик
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    # Добавляем обработчики
    if not logger.handlers:
        logger.addHandler(file_handler)
        logger.addHandler(console_handler)