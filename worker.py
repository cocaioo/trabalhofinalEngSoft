import json
import os
import time

import pika

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.processor import process_vote_intent

settings = get_settings()
QUEUE_NAME = settings.vote_queue_name
RABBITMQ_URL = settings.rabbitmq_url
POLL_INTERVAL = float(os.getenv("WORKER_POLL_INTERVAL", "1.0"))


def process_message(ch, method, properties, body):
    session = SessionLocal()
    try:
        data = json.loads(body.decode())
        process_vote_intent(session, data)
        ch.basic_ack(delivery_tag=method.delivery_tag)
    except Exception as exc:  # noqa: BLE001
        print("Erro ao processar mensagem:", exc)
        ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
    finally:
        session.close()


def main():
    if not RABBITMQ_URL:
        print("RABBITMQ_URL não definido. Worker ficará em modo ocioso.")
        while True:
            time.sleep(POLL_INTERVAL)
    params = pika.URLParameters(RABBITMQ_URL)
    connection = pika.BlockingConnection(params)
    channel = connection.channel()
    channel.queue_declare(queue=QUEUE_NAME, durable=True)
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(queue=QUEUE_NAME, on_message_callback=process_message)
    print("Worker aguardando mensagens na fila", QUEUE_NAME)
    channel.start_consuming()


if __name__ == "__main__":
    main()
