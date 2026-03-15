from time import sleep
from flask import Flask, request, jsonify, render_template
import boto3
import base64
import requests
import mysql.connector
import os
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

trigger_capture = False
capture_user_id = None
capture_in_progress = False
WEBHOOK_URL = os.getenv("WEBHOOK_URL")

S3_BUCKET = os.getenv("S3_BUCKET")
S3_REGION = os.getenv("S3_REGION")

s3 = boto3.client("s3", region_name=S3_REGION)


db_conn = mysql.connector.connect(
    host=os.getenv("DB_HOST"),
    user=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    database=os.getenv("DB_NAME")
)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/webhook", methods=["POST"])
def webhook():
    global trigger_capture, capture_user_id, capture_in_progress

    data = request.get_json(silent=True)

    if not data or "id" not in data:
        return jsonify(status="error", message="Invalid payload"), 400


    if capture_in_progress or trigger_capture:
        return jsonify(status="ignored", message="Capture already in progress")

    capture_user_id = data["id"]
    trigger_capture = True

    print(f"Webhook triggered for ID: {capture_user_id}")
    return jsonify(status="success", message="Camera triggered")


@app.route("/capture-status")
def capture_status():
    if trigger_capture and not capture_in_progress:
        return jsonify(trigger=True, user_id=capture_user_id)
    return jsonify(trigger=False)


@app.route("/upload-photo", methods=["POST"])
def upload_photo():
    global trigger_capture, capture_user_id, capture_in_progress

    capture_in_progress = True

    data = request.get_json()
    image_data = data["image"]
    user_id = data["user_id"]

    image_bytes = base64.b64decode(image_data.split(",")[1])

    s3.put_object(
        Bucket=S3_BUCKET,
        Key=f"{user_id}.jpg",
        Body=image_bytes,
        ContentType="image/jpeg"
    )

    print("hyyyyyy")

    # image_processing(image_bytes, user_id)

    print(f"Photo saved: raw/{user_id}.jpg")
    update_cpt_flag()
    trigger_capture = False
    capture_user_id = None
    capture_in_progress = False

    send_webhook()
    return jsonify(status="uploaded")


def update_cpt_flag():
    if capture_user_id is None or len(capture_user_id) > 10:
        print(f"Skipping DB update: capture_user_id='{capture_user_id}'")
        return
    try:
        cursor = db_conn.cursor()
        cursor.execute(
            "UPDATE users SET cpt = '0' WHERE id = %s",
            (capture_user_id,)
        )
        db_conn.commit()
        cursor.close()
        print(f"DB updated: cpt set to 0 for user {capture_user_id}")
    except Exception as e:
        print(f"DB update error: {e}")


def send_webhook():
    try:
        webhook_data = {
            'message': 'xxxx'
        }
        print("webhook send----------------------------")
        requests.post(WEBHOOK_URL, json=webhook_data, timeout=3)
    except Exception as e:
        print(f"Webhook error: {e}")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)