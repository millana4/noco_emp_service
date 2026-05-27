import asyncio
import logging
import pprint
from collections import defaultdict
from datetime import datetime, time, timedelta
from typing import List, Dict, Iterable, Callable, Awaitable

from .pivot_crud import create_pivot, update_pivot, archive_pivot, read_pivot
from .unloading_1c_crud import read_1c
from .utils import normalize_phones_string, values_to_set, phones_to_set, surname_to_str, detect_company_segment, mask_pii

logger = logging.getLogger(__name__)


# Время синхронизации выгрузки 1С со сводной таблицей
sync_times = [time(7, 45), time(8, 00)]



#__________________________________________________
#          ПОДГОТОВКА К СИНХРОНИЗАЦИИ
def aggregate_1c_users(users_data: List[Dict]) -> Dict[str, Dict]:
    """
    Агрегирует записи из таблицы Выгрузка 1С, где у сотрудника может быть несколько трудоустройств,
    в запись для сводной таблицы, где одному сотруднику соответствует одна запись.

    Из выгрузки приходят такие данные:
    {
      "list": [
        {
          "Id": 0,
          "SNILS": "string",
          "FIO": "string",
          "Previous_surname": "string",
          "Company": "string",
          "Department": "string",
          "Position": "string",
          "Is_main": "string",
          "Phone_private": "string",
          "Email_private": "string",
          "Date_employment": "string",
          "INN_org": 0,
          "Birthday": "string",
          "Last_update": "string"
        }
      ],
      "pageInfo": {
        "pageSize": 0,
        "totalRows": 0,
        "isFirstPage": true,
        "isLastPage": true,
        "page": 0
      }
    }
    """
    logger.info(f"Агрегация {len(users_data)} записей из 1С")
    users_by_snils = defaultdict(list)

    for i, row in enumerate(users_data):
        snils = row.get('SNILS')
        if snils:
            users_by_snils[snils].append(row)
        else:
            logger.warning(f"Строка {i} не содержит SNILS: {mask_pii(row.get('FIO', 'нет ФИО'))}")

    logger.info(f"Сгруппировано по СНИЛС: {len(users_by_snils)} уникальных пользователей")

    aggregated_users = {}

    for snils, rows in users_by_snils.items():
        logger.debug(f"Агрегация пользователя {mask_pii(snils)}")
        user = {
            "SNILS": snils,
            "FIO": None,
            "Previous_surname": None,
            "Company_segment": None,
            "Companies": set(),
            "Departments": set(),
            "Positions": set(),
            "Phones": set(),
            "Date_employment": None,
            "Is_archived": False,
            "Birthday": None
        }
        for row in rows:
            # FIO (одинаковое для всех строк)
            if user['FIO'] is None:
                user['FIO'] = row.get('FIO')

            # Previous_surname (одинаковое для всех строк)
            if user['Previous_surname'] is None:
                user['Previous_surname'] = row.get('Previous_surname')

            # Компании (разные) - добавляем в set
            company = row.get('Company')
            if company:
                user['Companies'].add(company.strip())

            # Определяю сегмент компании
            user['Company_segment'] = detect_company_segment(user['Companies'])

            # Отделы
            department = row.get('Department')
            if department:
                user['Departments'].add(department.strip())

            # Должности
            position = row.get('Position')
            if position:
                user['Positions'].add(position.strip())

            # Телефоны
            phone_private = row.get('Phone_private')
            if phone_private:
                phones = normalize_phones_string(phone_private)
                user['Phones'].update(phones)

            # Дата трудоустройства (самая ранняя)
            date_str = row.get('Date_employment')
            if date_str:
                try:
                    row_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                    if user['Date_employment'] is None or row_date < user['Date_employment']:
                        user['Date_employment'] = row_date
                except:
                    pass

            # Birthday (одинаковое для всех строк)
            if user['Birthday'] is None:
                user['Birthday'] = row.get('Birthday')

        # Преобразуем set в строку через запятую и пробел
        user['Companies'] = ', '.join(sorted(user['Companies'])) if user['Companies'] else None
        user['Departments'] = ', '.join(sorted(user['Departments'])) if user['Departments'] else None
        user['Positions'] = ', '.join(sorted(user['Positions'])) if user['Positions'] else None
        user['Phones'] = list(user['Phones']) if user['Phones'] else None
        user['Date_employment'] = user['Date_employment'].isoformat() if user['Date_employment'] else None

        aggregated_users[snils] = user
        logger.debug(f"Успешно агрегирован пользователь: {mask_pii(user['FIO'])}")

    logger.info(f"Агрегация завершена, создано {len(aggregated_users)} пользователей")
    return aggregated_users



def pivot_data_changed(existing: Dict, new: Dict) -> bool:
    # 1. Простые поля — строгое сравнение
    if (existing.get('FIO') or '') != (new.get('FIO') or ''):
        return True

    if surname_to_str(existing.get('Previous_surname')) != surname_to_str(new.get('Previous_surname')):
        return True

    # 2. Поля-множества
    set_fields = ('Companies', 'Departments', 'Positions')

    for field in set_fields:
        old_set = values_to_set(existing.get(field))
        new_set = values_to_set(new.get(field))
        if old_set != new_set:
            return True

    # 3. Телефоны
    old_phones = phones_to_set(existing.get('Phones'))
    new_phones = phones_to_set(new.get('Phones'))

    if old_phones != new_phones:
        return True

    return False


# __________________________________________________________
#            СИНХРОНИЗАЦИЯ С ВЫГРУЗКОЙ 1С

async def sync_pivot():
    """Синхронизация пользователей со сводной таблицей по ключевым данным"""

    logger.info("Начало синхронизации c 1С")
    try:
        all_1c_data = await read_1c()
        if not all_1c_data:
            logger.warning("Нет данных из 1С")
            return

        users_from_1c = aggregate_1c_users(all_1c_data)
        users_in_pivot_list = await read_pivot()

        # Преобразуем список в словарь {snils: record}
        users_in_pivot = {user.get('SNILS'): user for user in users_in_pivot_list if user.get('SNILS')}

        logger.info("Начало синхронизация пользователей со сводной таблицей")
        logger.info(f"Получено из 1С: {len(users_from_1c)} пользователей")
        logger.info(f"В сводной таблице: {len(users_in_pivot)} пользователей")

        created_count = 0
        updated_count = 0
        unchanged_count = 0
        archived_count = 0
        error_count = 0

        # Обработка пользователей из 1С
        for snils, user in users_from_1c.items():
            logger.debug(f"Обработка пользователя: СНИЛС={mask_pii(snils)}, ФИО={mask_pii(user.get('FIO'))}")

            new_data = {
                'SNILS': user.get('SNILS'),
                'FIO': user.get('FIO'),
                'Previous_surname': user.get('Previous_surname'),
                'Company_segment': user.get('Company_segment'),
                'Companies': user.get('Companies'),
                'Departments': user.get('Departments'),
                'Positions': user.get('Positions'),
                'Phones': user.get('Phones'),
                'Date_employment': user.get('Date_employment'),
                'Birthday': user.get('Birthday')
            }

            date_was_added_now = False

            if snils in users_in_pivot:
                existing_data = users_in_pivot[snils]
                logger.debug(f"Пользователь существует в сводной таблице")

                # Сохраняем существующую дату устройства
                existing_date = existing_data.get('Date_employment')
                if existing_date:
                    new_data['Date_employment'] = existing_date
                else:
                    if user.get('Date_employment'):
                        new_data['Date_employment'] = user.get('Date_employment')
                        date_was_added_now = True
                    else:
                        new_data['Date_employment'] = None

                # Проверка изменений
                if pivot_data_changed(existing_data, new_data) or date_was_added_now:
                    logger.debug(f"Обновление данных пользователя: {mask_pii(user.get('FIO'))} (СНИЛС: {mask_pii(snils)})")
                    new_data['Is_archived'] = False
                    success = await update_pivot(existing_data['Id'], new_data)
                    if success:
                        updated_count += 1
                        logger.debug(f"Обновлён: {mask_pii(user.get('FIO'))}")
                    else:
                        logger.debug(f"Без изменений: {mask_pii(user.get('FIO'))}")
                        unchanged_count += 1

            else:
                logger.debug(f"Новый пользователь: {mask_pii(user.get('FIO'))} (СНИЛС: {mask_pii(snils)})")
                success = await create_pivot(new_data)
                if success:
                    created_count += 1

        # Архивирование пользователей, которых больше нет в 1С
        users_to_archive = {
            snils for snils in users_in_pivot.keys()
            if snils not in users_from_1c
        }

        for snils in users_to_archive:
            try:
                user_data = users_in_pivot[snils]
                fio = user_data.get('FIO', 'нет ФИО')

                if not user_data['Is_archived']:
                    success = await archive_pivot(user_data['Id'], user_data)
                    if success:
                        archived_count += 1
                        logger.debug(f"Архивирован: {mask_pii(fio)} (СНИЛС: {mask_pii(snils)})")
            except Exception as e:
                logger.error(f"Ошибка архивации пользователя {mask_pii(snils)}: {e}", exc_info=True)
                error_count += 1

        logger.info("Синхронизация сводной таблицы завершена")
        logger.info(f"ИТОГО: создано={created_count}, обновлено={updated_count}, без изменений={unchanged_count}, "
                    f"архивировано={archived_count}, ошибок={error_count}")

        logger.info("Синхронизация 1С завершена")

    except Exception as e:
        logger.error(f"Ошибка синхронизации 1С: {e}", exc_info=True)


# _________________________________________________
#              ЗАПУСКИ СИНХРОНИЗАЦИЙ

async def start_sync_scheduler():
    logger.info("Планировщик задач запущен")

    await asyncio.gather(
        run_daily_task(
            name="Синхронизация сводной таблицы",
            times=sync_times,
            task=sync_pivot,
        ),
    )


async def run_daily_task(
    *,
    name: str,
    times: Iterable[time],
    task: Callable[[], Awaitable[None]],
):
    logger.info(
        f"{name} будет запускаться в "
        f"{', '.join(t.strftime('%H:%M') for t in times)} МСК"
    )

    while True:
        now_utc = datetime.utcnow()
        now_msk = now_utc + timedelta(hours=3)

        # ищем ближайшее время запуска
        next_run = min(
            (
                datetime.combine(now_msk.date(), t)
                + (timedelta(days=1) if datetime.combine(now_msk.date(), t) <= now_msk else timedelta())
                for t in times
            )
        )

        await asyncio.sleep((next_run - now_msk).total_seconds())

        try:
            logger.info(f"Запуск задачи: {name}")
            await task()
        except Exception:
            logger.exception(f"Ошибка в задаче {name}")

        await asyncio.sleep(5)  # защита от повторного запуска