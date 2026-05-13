import logging

from typing import Dict, List

from app.nocodb_dao import NocoDBClient
from config import Config


logger = logging.getLogger(__name__)


# Методы для таблицы с выгрузкой
async def read_1c() -> List[Dict]:
    """
    Получает всех пользователей из таблицы выгрузки 1С NocoDB (DATA_1C_TABLE_ID)
    """
    try:
        async with NocoDBClient() as client:
            result = await client.get_all(table_id=Config.DATA_1C_TABLE_ID)

            logger.info(f"Получено {len(result)} записей из таблицы 1С")
            return result

    except Exception as e:
        logger.error(f"Ошибка при получении пользователей из таблицы 1С: {str(e)}")
        return []