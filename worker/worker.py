import pika
import psycopg2
import time

def get_db_connection():
    return psycopg2.connect(
        host="db",
        database="secure_system",
        user="admin",
        password="admin"
    )

def log_to_db(request_id, state):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO audit_logs (service_name, request_id, action, status, source) VALUES (%s, %s, %s, %s, %s)",
        ("worker", request_id, state, "success", "service")
    )
    cur.execute(
        "INSERT INTO request_states (request_id, state) VALUES (%s, %s)",
        (request_id, state)
    )
    conn.commit(); cur.close(); conn.close()


def callback(ch, method, properties, body):
    message = body.decode()
    request_id = message.split(" from ")[0]
    log_to_db(request_id, "CONSUMED")
    log_to_db(request_id, "PROCESSED")
    ch.basic_ack(delivery_tag=method.delivery_tag)

def start_worker():
    while True:
        try:
            print("Trying to connect to RabbitMQ...", flush=True)

            connection = pika.BlockingConnection(
                pika.ConnectionParameters(
                    host="rabbitmq",
                    heartbeat=600,
                    blocked_connection_timeout=300
                )
            )

            channel = connection.channel()
            channel.queue_declare(queue="tasks")

            channel.basic_consume(
                queue="tasks",
                on_message_callback=callback
            )

            print("Worker connected and waiting...", flush=True)
            channel.start_consuming()

        except Exception as e:
            print("RabbitMQ ERROR:", e, flush=True)
            print("Retrying in 5 seconds...", flush=True)
            time.sleep(5)

if __name__ == "__main__":
    start_worker()