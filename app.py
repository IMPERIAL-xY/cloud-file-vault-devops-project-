"""S3 File Vault - Flask backend.

Upload files to a private S3 bucket, list them, preview them inside the
website using short-lived presigned URLs, download and delete them.

No AWS keys are used: boto3 picks up credentials from the IAM Role that is
attached to the EC2 instance.
"""
import os
import logging
from datetime import datetime, timezone

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from werkzeug.utils import secure_filename

# ----- Settings from the .env file -----
BUCKET = os.environ["S3_BUCKET"]
REGION = os.environ.get("AWS_REGION", "ap-southeast-2")  # MUST match the bucket's region
PREFIX = "vault/"          # all files are stored inside this folder in S3
MAX_MB = 10
ALLOWED = {"png", "jpg", "jpeg", "gif", "webp", "pdf", "txt", "csv",
           "json", "docx", "xlsx", "pptx", "zip"}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_MB * 1024 * 1024
app.secret_key = os.environ.get("SECRET_KEY", "dev")
logging.basicConfig(level=logging.INFO)
log = app.logger

# No access keys needed: boto3 uses the EC2 IAM Role automatically.
# The endpoint is pinned to the bucket's region so presigned links are valid.
s3 = boto3.client(
    "s3",
    region_name=REGION,
    endpoint_url=f"https://s3.{REGION}.amazonaws.com",
    config=Config(signature_version="s3v4"),
)


def allowed(name):
    """Return True if the file extension is in the allowed list."""
    return "." in name and name.rsplit(".", 1)[1].lower() in ALLOWED


def human_size(n):
    """Convert bytes to a readable size such as 1.5 MB."""
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024
    return f"{n:.1f} TB"


@app.route("/")
def index():
    """Profile front page."""
    return render_template("index.html")


@app.route("/vault")
def vault():
    """List all files stored in the S3 bucket."""
    files = []
    try:
        paginator = s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=BUCKET, Prefix=PREFIX):
            for obj in page.get("Contents", []):
                name = obj["Key"][len(PREFIX):]
                if not name:
                    continue
                files.append({
                    "name": name,
                    "size": human_size(obj["Size"]),
                    "date": obj["LastModified"].strftime("%d %b %Y, %H:%M UTC"),
                    "modified": obj["LastModified"],
                })
        files.sort(key=lambda f: f["modified"], reverse=True)
    except (ClientError, BotoCoreError) as e:
        log.error("List failed: %s", e)
        flash("Could not load files from S3.", "danger")
    return render_template("vault.html", files=files, max_mb=MAX_MB)


@app.route("/upload", methods=["POST"])
def upload():
    """Send the chosen file straight to S3."""
    f = request.files.get("file")
    if not f or f.filename == "":
        flash("Please choose a file first.", "warning")
        return redirect(url_for("vault"))
    filename = secure_filename(f.filename)
    if not filename or not allowed(filename):
        flash("This file type is not allowed.", "danger")
        return redirect(url_for("vault"))
    try:
        s3.upload_fileobj(
            f, BUCKET, PREFIX + filename,
            ExtraArgs={"ContentType": f.mimetype or "application/octet-stream"},
        )
        flash(f"Uploaded {filename} to S3.", "success")
    except (ClientError, BotoCoreError) as e:
        log.error("Upload failed: %s", e)
        flash("Upload failed.", "danger")
    return redirect(url_for("vault"))


@app.route("/url/<path:name>")
def file_url(name):
    """Make a temporary (5 minute) link so the file can be shown or downloaded."""
    mode = request.args.get("mode", "view")
    disposition = "inline" if mode == "view" else "attachment"
    try:
        url = s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": BUCKET, "Key": PREFIX + name,
                    "ResponseContentDisposition": disposition},
            ExpiresIn=300,
        )
        return jsonify({"url": url})
    except (ClientError, BotoCoreError) as e:
        log.error("Presign failed: %s", e)
        return jsonify({"error": "failed"}), 500


@app.route("/delete/<path:name>", methods=["POST"])
def delete(name):
    """Delete a file from S3."""
    try:
        s3.delete_object(Bucket=BUCKET, Key=PREFIX + name)
        flash(f"Deleted {name}.", "success")
    except (ClientError, BotoCoreError) as e:
        log.error("Delete failed: %s", e)
        flash("Delete failed.", "danger")
    return redirect(url_for("vault"))


@app.route("/health")
def health():
    """Simple health check for monitoring."""
    return {"status": "ok", "time": datetime.now(timezone.utc).isoformat()}


@app.errorhandler(413)
def too_large(_):
    flash(f"File too large. Maximum is {MAX_MB} MB.", "danger")
    return redirect(url_for("vault"))
