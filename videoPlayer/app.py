from dotenv import load_dotenv
load_dotenv()

from flask import Flask, jsonify, render_template
import boto3
import random
import json
import urllib.parse
import os

AWS_REGION = os.getenv("AWS_REGION")
BUCKET_NAME = os.getenv("BUCKET_NAME")
QUEUE_URL = os.getenv("QUEUE_URL")
VIDEO_PREFIX = os.getenv("VIDEO_PREFIX")

app = Flask(__name__)
last_video_key = None

s3 = boto3.client("s3", region_name=AWS_REGION)
sqs = boto3.client("sqs", region_name=AWS_REGION)

def get_random_video():
    global last_video_key

    response = s3.list_objects_v2(
        Bucket=BUCKET_NAME,
        Prefix=VIDEO_PREFIX
    )

    videos = [
        obj["Key"]
        for obj in response.get("Contents", [])
        if obj["Key"].endswith(".mp4")
    ]

    if not videos:
        return None

    if len(videos) == 1:
        last_video_key = videos[0]
        return videos[0]

    choice = random.choice(videos)
    while choice == last_video_key:
        choice = random.choice(videos)

    last_video_key = choice
    return choice


def presigned_video_url(key, expires=3600):
    return s3.generate_presigned_url(
        "get_object",
        Params={
            "Bucket": BUCKET_NAME,
            "Key": key
        },
        ExpiresIn=expires
    )


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/next-video")
def next_video():
    global last_video_key

    response = sqs.receive_message(
        QueueUrl=QUEUE_URL,
        MaxNumberOfMessages=1,
        WaitTimeSeconds=1
    )

    if "Messages" in response:
        msg = response["Messages"][0]

        try:
            body = json.loads(msg["Body"])
        except json.JSONDecodeError:
            body = {}

        records = body.get("Records")

        # Handle valid S3 event message
        if records and len(records) > 0:
            record = records[0]

            video_key = urllib.parse.unquote_plus(
                record["s3"]["object"]["key"]
            )

            last_video_key = video_key

            sqs.delete_message(
                QueueUrl=QUEUE_URL,
                ReceiptHandle=msg["ReceiptHandle"]
            )

            return jsonify({
                "url": presigned_video_url(video_key),
                "source": "sqs"
            })

        # Invalid / non-S3 message → delete it
        sqs.delete_message(
            QueueUrl=QUEUE_URL,
            ReceiptHandle=msg["ReceiptHandle"]
        )

    # Fallback: random video from S3
    video_key = get_random_video()
    if not video_key:
        return jsonify({"error": "No videos found"}), 404

    return jsonify({
        "url": presigned_video_url(video_key),
        "source": "random"
    })


if __name__ == "__main__":
    app.run(debug=True, port=5000)