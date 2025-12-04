import json
from typing import Callable, Optional

import pika

from app.core.config import get_settings

settings = get_settings()


class VoteProducer:
    def __init__(self):
        self.url = settings.rabbitmq_url
        self.queue = settings.vote_queue_name
        self.enabled = bool(self.url)
        self._connection = None
        self._channel = None
        if self.enabled:
            params = pika.URLParameters(self.url)
            self._connection = pika.BlockingConnection(params)
            self._channel = self._connection.channel()
            self._channel.queue_declare(queue=self.queue, durable=True)

    def publish(self, message: dict):
        if not self.enabled:
            raise RuntimeError("RabbitMQ não configurado")
        body = json.dumps(message)
        self._channel.basic_publish(
            exchange="",
            routing_key=self.queue,
            body=body,
            properties=pika.BasicProperties(delivery_mode=2),  # make message persistent
        )

    def close(self):
        try:
            if self._connection:
                self._connection.close()
        except Exception:
            pass


producer_singleton: Optional[VoteProducer] = None


def get_producer() -> VoteProducer:
    global producer_singleton
    if producer_singleton is None:
        producer_singleton = VoteProducer()
    return producer_singleton


def publish_vote_intent(message: dict, fallback: Optional[Callable[[dict], None]] = None):
    """Publish vote intent to RabbitMQ; if not configured, use fallback processor."""
    if settings.rabbitmq_url:
        prod = get_producer()
        prod.publish(message)
    else:
        if fallback:
            fallback(message)
        else:
            raise RuntimeError("RabbitMQ não configurado e sem fallback definido")
