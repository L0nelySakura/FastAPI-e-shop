from app.events.consumer import try_mark_processed


async def test_first_processing_succeeds(db_session):
    result = await try_mark_processed(db_session, event_id="evt-1", consumer_name="warehouse-service")
    assert result is True


async def test_duplicate_event_is_skipped(db_session):
    """
    Симулируем at-least-once доставку: Kafka присылает одно и то же событие
    дважды (например, из-за retry после сетевого сбоя). Второй вызов
    try_mark_processed должен вернуть False — это и есть механизм, который
    защищает от повторной отправки письма / повторного списания склада.
    """
    first = await try_mark_processed(db_session, event_id="evt-2", consumer_name="warehouse-service")
    second = await try_mark_processed(db_session, event_id="evt-2", consumer_name="warehouse-service")

    assert first is True
    assert second is False


async def test_same_event_different_consumers_both_process(db_session):
    """
    Одно и то же событие ОБЯЗАНО быть обработано каждым независимым
    подписчиком отдельно — идемпотентность считается ПО ПАРЕ
    (event_id, consumer_name), а не только по event_id. Иначе warehouse
    обработал бы событие, и notification решил бы, что оно уже "занято".
    """
    warehouse_result = await try_mark_processed(db_session, event_id="evt-3", consumer_name="warehouse-service")
    notification_result = await try_mark_processed(db_session, event_id="evt-3", consumer_name="notification-service")

    assert warehouse_result is True
    assert notification_result is True
