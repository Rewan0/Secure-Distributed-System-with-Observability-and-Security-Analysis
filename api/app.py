from flask import Flask, request, jsonify
import uuid
import os
import psycopg2
import pika
import jwt
from datetime import datetime

app = Flask(__name__)

INSTANCE_NAME = os.getenv("INSTANCE_NAME", "api")
JWT_SECRET = "mysecretkey"

def get_db_connection():
    return psycopg2.connect(
        host="db",
        database="secure_system",
        user="admin",
        password="admin"
    )

def log_event(request_id, service, action, status, source):
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        cur.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id SERIAL PRIMARY KEY,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                service_name TEXT,
                request_id TEXT,
                action TEXT,
                status TEXT,
                source TEXT
            );
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS request_states (
                id SERIAL PRIMARY KEY,
                request_id TEXT,
                state TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        cur.execute(
            "INSERT INTO audit_logs (service_name, request_id, action, status, source) VALUES (%s, %s, %s, %s, %s)",
            (service, request_id, action, status, source)
        )

        cur.execute(
            "INSERT INTO request_states (request_id, state) VALUES (%s, %s)",
            (request_id, action)
        )

        conn.commit()
        cur.close()
        conn.close()

    except Exception as e:
        print("DB ERROR:", e, flush=True)

def verify_jwt():
    auth_header = request.headers.get("Authorization")

    if not auth_header:
        return False, "Missing token"

    try:
        token = auth_header.split(" ")[1]
        jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        return True, "Valid token"
    except Exception:
        return False, "Invalid token"

@app.route("/", methods=["GET"])
def home():
    return f"{INSTANCE_NAME} is running", 200

@app.route("/task", methods=["POST"])
def task():
    request_id = str(uuid.uuid4())
    data = request.get_json(silent=True) or {}

    log_event(request_id, INSTANCE_NAME, "RECEIVED", "success", "client")

    valid, msg = verify_jwt()

    if not valid:
        log_event(request_id, INSTANCE_NAME, "FAILED", "failure", "client")
        return jsonify({
            "message": msg,
            "request_id": request_id
        }), 401

    log_event(request_id, INSTANCE_NAME, "AUTHENTICATED", "success", "client")

    try:
        connection = pika.BlockingConnection(
            pika.ConnectionParameters(host="rabbitmq")
        )
        channel = connection.channel()
        channel.queue_declare(queue="tasks")

        channel.basic_publish(
            exchange="",
            routing_key="tasks",
            body=f"{request_id} from {INSTANCE_NAME}"
        )

        connection.close()
        log_event(request_id, INSTANCE_NAME, "QUEUED", "success", "service")

    except Exception as e:
        print("RabbitMQ ERROR:", e, flush=True)
        log_event(request_id, INSTANCE_NAME, "FAILED", "failure", "service")

    return jsonify({
        "message": "Task received successfully",
        "instance": INSTANCE_NAME,
        "request_id": request_id,
        "data": data
    }), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)