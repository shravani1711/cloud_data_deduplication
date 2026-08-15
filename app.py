import csv
import hashlib
import io
import json
import os
import traceback

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash
)

from flask_login import (
    LoginManager,
    login_user,
    logout_user,
    login_required,
    current_user
)

from flask_bcrypt import Bcrypt
from werkzeug.utils import secure_filename

from config import Config
from models import db, User, DataRecord, UploadBatch


# ============================================================
# FLASK APPLICATION
# ============================================================

app = Flask(__name__)
app.config.from_object(Config)


# ============================================================
# AWS CONFIGURATION
# ============================================================

AWS_ACCESS_KEY_ID = app.config.get("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = app.config.get("AWS_SECRET_ACCESS_KEY")
AWS_REGION = app.config.get("AWS_REGION")
AWS_BUCKET_NAME = app.config.get("AWS_BUCKET_NAME")


# ============================================================
# VALIDATE AWS CONFIGURATION
# ============================================================

if not AWS_ACCESS_KEY_ID:
    raise RuntimeError(
        "AWS_ACCESS_KEY_ID is missing in .env"
    )

if not AWS_SECRET_ACCESS_KEY:
    raise RuntimeError(
        "AWS_SECRET_ACCESS_KEY is missing in .env"
    )

if not AWS_REGION:
    raise RuntimeError(
        "AWS_REGION is missing in .env"
    )

if not AWS_BUCKET_NAME:
    raise RuntimeError(
        "AWS_BUCKET_NAME is missing in .env"
    )


# Make sure values are strings
if not isinstance(AWS_ACCESS_KEY_ID, str):
    raise RuntimeError(
        "AWS_ACCESS_KEY_ID must be a string."
    )

if not isinstance(AWS_SECRET_ACCESS_KEY, str):
    raise RuntimeError(
        "AWS_SECRET_ACCESS_KEY must be a string."
    )

if not isinstance(AWS_REGION, str):
    raise RuntimeError(
        "AWS_REGION must be a string."
    )

if not isinstance(AWS_BUCKET_NAME, str):
    raise RuntimeError(
        "AWS_BUCKET_NAME must be a string."
    )


# Remove accidental spaces
AWS_ACCESS_KEY_ID = AWS_ACCESS_KEY_ID.strip()
AWS_SECRET_ACCESS_KEY = AWS_SECRET_ACCESS_KEY.strip()
AWS_REGION = AWS_REGION.strip()
AWS_BUCKET_NAME = AWS_BUCKET_NAME.strip()


if not AWS_BUCKET_NAME:
    raise RuntimeError(
        "AWS_BUCKET_NAME is empty."
    )


# ============================================================
# AWS S3 CLIENT
# ============================================================

print("=" * 70)
print("AWS CONFIGURATION")
print("=" * 70)
print("AWS Region :", AWS_REGION)
print("AWS Bucket :", AWS_BUCKET_NAME)
print("AWS Key    : Loaded")
print("AWS Secret : Loaded")
print("=" * 70)


try:

    s3 = boto3.client(
        "s3",
        aws_access_key_id=AWS_ACCESS_KEY_ID,
        aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
        region_name=AWS_REGION
    )

except Exception as error:

    print("=" * 70)
    print("AWS CLIENT ERROR")
    print("=" * 70)
    print(str(error))
    print("=" * 70)

    raise RuntimeError(
        f"Unable to create AWS S3 client: {error}"
    )


# ============================================================
# FLASK DATABASE
# ============================================================

db.init_app(app)


# ============================================================
# BCRYPT
# ============================================================

bcrypt = Bcrypt(app)


# ============================================================
# LOGIN MANAGER
# ============================================================

login_manager = LoginManager(app)

login_manager.login_view = "login"
login_manager.login_message = "Please login first."


@login_manager.user_loader
def load_user(user_id):

    try:

        return db.session.get(
            User,
            int(user_id)
        )

    except (ValueError, TypeError):

        return None


# ============================================================
# CREATE DATABASE
# ============================================================

with app.app_context():

    # Create instance folder
    os.makedirs(
        app.instance_path,
        exist_ok=True
    )

    # Create database tables
    db.create_all()

    # --------------------------------------------------------
    # DATABASE MIGRATION
    # --------------------------------------------------------

    from sqlalchemy import inspect, text

    inspector = inspect(
        db.engine
    )

    table_names = inspector.get_table_names()

    # --------------------------------------------------------
    # UploadBatch migration
    # --------------------------------------------------------

    if "upload_batches" in table_names:

        upload_batch_columns = {
            column["name"]
            for column in inspector.get_columns(
                "upload_batches"
            )
        }

        if "file_hash" not in upload_batch_columns:

            print(
                "Adding file_hash column to upload_batches..."
            )

            db.session.execute(
                text(
                    """
                    ALTER TABLE upload_batches
                    ADD COLUMN file_hash VARCHAR(64)
                    NOT NULL DEFAULT ''
                    """
                )
            )

            db.session.commit()

            print(
                "file_hash column added successfully."
            )


# ============================================================
# HOME PAGE
# ============================================================

@app.route("/")
def index():

    if current_user.is_authenticated:

        return redirect(
            url_for("dashboard")
        )

    return render_template(
        "index.html"
    )


# ============================================================
# REGISTER
# ============================================================

@app.route(
    "/register",
    methods=["GET", "POST"]
)
def register():

    if current_user.is_authenticated:

        return redirect(
            url_for("dashboard")
        )

    if request.method == "POST":

        username = request.form.get(
            "username",
            ""
        ).strip()

        email = request.form.get(
            "email",
            ""
        ).strip().lower()

        password = request.form.get(
            "password",
            ""
        )

        confirm_password = request.form.get(
            "confirm_password",
            ""
        )

        # ----------------------------------------------------
        # Validation
        # ----------------------------------------------------

        if not username:

            flash(
                "Username is required.",
                "danger"
            )

            return redirect(
                url_for("register")
            )

        if not email:

            flash(
                "Email is required.",
                "danger"
            )

            return redirect(
                url_for("register")
            )

        if not password:

            flash(
                "Password is required.",
                "danger"
            )

            return redirect(
                url_for("register")
            )

        if len(password) < 6:

            flash(
                "Password must contain at least 6 characters.",
                "danger"
            )

            return redirect(
                url_for("register")
            )

        if password != confirm_password:

            flash(
                "Passwords do not match.",
                "danger"
            )

            return redirect(
                url_for("register")
            )

        # ----------------------------------------------------
        # Existing email
        # ----------------------------------------------------

        existing_user = User.query.filter_by(
            email=email
        ).first()

        if existing_user:

            flash(
                "An account with this email already exists.",
                "warning"
            )

            return redirect(
                url_for("register")
            )

        # ----------------------------------------------------
        # Create user
        # ----------------------------------------------------

        try:

            hashed_password = (
                bcrypt
                .generate_password_hash(password)
                .decode("utf-8")
            )

            new_user = User(
                username=username,
                email=email,
                password=hashed_password
            )

            db.session.add(
                new_user
            )

            db.session.commit()

        except Exception as error:

            db.session.rollback()

            flash(
                f"Unable to create account: {error}",
                "danger"
            )

            return redirect(
                url_for("register")
            )

        flash(
            "Registration successful. Please login.",
            "success"
        )

        return redirect(
            url_for("login")
        )

    return render_template(
        "register.html"
    )


# ============================================================
# LOGIN
# ============================================================

@app.route(
    "/login",
    methods=["GET", "POST"]
)
def login():

    if current_user.is_authenticated:

        return redirect(
            url_for("dashboard")
        )

    if request.method == "POST":

        email = request.form.get(
            "email",
            ""
        ).strip().lower()

        password = request.form.get(
            "password",
            ""
        )

        user = User.query.filter_by(
            email=email
        ).first()

        if user and bcrypt.check_password_hash(
            user.password,
            password
        ):

            login_user(
                user
            )

            flash(
                "Login successful.",
                "success"
            )

            return redirect(
                url_for("dashboard")
            )

        flash(
            "Invalid email or password.",
            "danger"
        )

    return render_template(
        "login.html"
    )


# ============================================================
# LOGOUT
# ============================================================

@app.route("/logout")
@login_required
def logout():

    logout_user()

    flash(
        "You have been logged out.",
        "success"
    )

    return redirect(
        url_for("index")
    )


# ============================================================
# DASHBOARD
# ============================================================

@app.route("/dashboard")
@login_required
def dashboard():

    total_records = DataRecord.query.filter_by(
        user_id=current_user.id
    ).count()

    upload_batches = UploadBatch.query.filter_by(
        user_id=current_user.id
    ).order_by(
        UploadBatch.created_at.desc()
    ).all()

    total_uploads = len(
        upload_batches
    )

    duplicate_prevented = sum(
        batch.duplicate_rows or 0
        for batch in upload_batches
    )

    recent_records = DataRecord.query.filter_by(
        user_id=current_user.id
    ).order_by(
        DataRecord.created_at.desc()
    ).limit(5).all()

    return render_template(
        "dashboard.html",
        total_records=total_records,
        total_uploads=total_uploads,
        duplicate_prevented=duplicate_prevented,
        recent_records=recent_records
    )


# ============================================================
# UPLOAD CSV
# ============================================================

@app.route(
    "/upload",
    methods=["GET", "POST"]
)
@login_required
def upload():

    if request.method == "GET":

        return render_template(
            "upload.html"
        )

    # ========================================================
    # GET FILE
    # ========================================================

    uploaded_file = request.files.get(
        "file"
    )

    if not uploaded_file:

        flash(
            "Please select a CSV file.",
            "danger"
        )

        return redirect(
            url_for("upload")
        )

    if not uploaded_file.filename:

        flash(
            "Please select a CSV file.",
            "danger"
        )

        return redirect(
            url_for("upload")
        )

    # ========================================================
    # CLEAN FILENAME
    # ========================================================

    original_filename = uploaded_file.filename.strip()

    filename = secure_filename(
        original_filename
    )

    if not filename:

        flash(
            "Invalid filename.",
            "danger"
        )

        return redirect(
            url_for("upload")
        )

    # ========================================================
    # CHECK CSV EXTENSION
    # ========================================================

    if not filename.lower().endswith(".csv"):

        flash(
            "Only CSV files are supported.",
            "danger"
        )

        return redirect(
            url_for("upload")
        )

    # ========================================================
    # READ FILE
    # ========================================================

    try:

        file_bytes = uploaded_file.read()

    except Exception as error:

        flash(
            f"Unable to read uploaded file: {error}",
            "danger"
        )

        return redirect(
            url_for("upload")
        )

    if not file_bytes:

        flash(
            "The selected CSV file is empty.",
            "danger"
        )

        return redirect(
            url_for("upload")
        )

    # ========================================================
    # FILE HASH
    # ========================================================

    file_hash = hashlib.sha256(
        file_bytes
    ).hexdigest()

    # ========================================================
    # CHECK COMPLETE FILE DUPLICATE
    # ========================================================

    try:

        existing_batch = UploadBatch.query.filter_by(
            user_id=current_user.id,
            file_hash=file_hash
        ).first()

    except Exception as error:

        db.session.rollback()

        flash(
            f"Unable to check duplicate file: {error}",
            "danger"
        )

        return redirect(
            url_for("upload")
        )

    if existing_batch:

        if existing_batch.created_at:

            created_text = (
                existing_batch.created_at.strftime(
                    "%d %b %Y at %I:%M %p"
                )
            )

        else:

            created_text = "an earlier date"

        flash(
            f'File already exists. '
            f'"{existing_batch.filename}" '
            f'was uploaded on {created_text}. '
            f'The same file was not uploaded again.',
            "warning"
        )

        return redirect(
            url_for("upload")
        )

    # ========================================================
    # CSV VARIABLES
    # ========================================================

    total_rows = 0
    unique_rows = 0
    duplicate_rows = 0
    invalid_rows = 0

    seen_hashes = set()

    records_to_add = []

    # ========================================================
    # PROCESS CSV
    # ========================================================

    try:

        csv_text = file_bytes.decode(
            "utf-8-sig"
        )

        text_stream = io.StringIO(
            csv_text
        )

        reader = csv.DictReader(
            text_stream
        )

        # ----------------------------------------------------
        # Header check
        # ----------------------------------------------------

        if not reader.fieldnames:

            flash(
                "The CSV file is empty or has no header row.",
                "danger"
            )

            return redirect(
                url_for("upload")
            )

        # ----------------------------------------------------
        # Clean headers
        # ----------------------------------------------------

        cleaned_headers = []

        for header in reader.fieldnames:

            if header is None:

                continue

            cleaned_headers.append(
                str(header).strip()
            )

        if not cleaned_headers:

            flash(
                "The CSV file does not contain valid headers.",
                "danger"
            )

            return redirect(
                url_for("upload")
            )

        # ====================================================
        # PROCESS ROWS
        # ====================================================

        for row in reader:

            total_rows += 1

            cleaned_row = {}

            for key, value in row.items():

                if key is None:

                    continue

                clean_key = str(
                    key
                ).strip()

                if value is None:

                    clean_value = ""

                else:

                    clean_value = str(
                        value
                    ).strip()

                cleaned_row[
                    clean_key
                ] = clean_value

            # ------------------------------------------------
            # Empty row
            # ------------------------------------------------

            if not any(
                cleaned_row.values()
            ):

                invalid_rows += 1

                continue

            # ------------------------------------------------
            # Normalize row
            # ------------------------------------------------

            normalized_row = json.dumps(
                cleaned_row,
                sort_keys=True,
                ensure_ascii=False,
                separators=(
                    ",",
                    ":"
                )
            )

            # ------------------------------------------------
            # Row hash
            # ------------------------------------------------

            record_hash = hashlib.sha256(
                normalized_row.encode(
                    "utf-8"
                )
            ).hexdigest()

            # ------------------------------------------------
            # Duplicate inside same CSV
            # ------------------------------------------------

            if record_hash in seen_hashes:

                duplicate_rows += 1

                continue

            seen_hashes.add(
                record_hash
            )

            # ------------------------------------------------
            # Duplicate in database
            # ------------------------------------------------

            existing_record = DataRecord.query.filter_by(
                user_id=current_user.id,
                record_hash=record_hash
            ).first()

            if existing_record:

                duplicate_rows += 1

                continue

            # ------------------------------------------------
            # Prepare database record
            # ------------------------------------------------

            record = DataRecord(
                user_id=current_user.id,
                data_json=normalized_row,
                record_hash=record_hash,
                source_file=filename
            )

            records_to_add.append(
                record
            )

            unique_rows += 1

    except UnicodeDecodeError:

        flash(
            "Unable to read the CSV file. "
            "Please save your CSV file using UTF-8 encoding.",
            "danger"
        )

        return redirect(
            url_for("upload")
        )

    except csv.Error as error:

        flash(
            f"CSV format error: {error}",
            "danger"
        )

        return redirect(
            url_for("upload")
        )

    except Exception as error:

        print("=" * 70)
        print("CSV PROCESSING ERROR")
        print("=" * 70)
        print(
            f"Error type: {type(error).__name__}"
        )
        print(
            f"Error message: {str(error)}"
        )
        traceback.print_exc()
        print("=" * 70)

        flash(
            f"Unable to process CSV file: {error}",
            "danger"
        )

        return redirect(
            url_for("upload")
        )

    # ========================================================
    # AWS S3 UPLOAD
    # ========================================================

    s3_key = (
        f"uploads/"
        f"{current_user.id}/"
        f"{file_hash}_"
        f"{filename}"
    )

    print("=" * 70)
    print("S3 UPLOAD")
    print("=" * 70)
    print(
        "Bucket:",
        AWS_BUCKET_NAME
    )
    print(
        "Region:",
        AWS_REGION
    )
    print(
        "S3 Key:",
        s3_key
    )
    print(
        "Filename:",
        filename
    )
    print(
        "File size:",
        len(file_bytes),
        "bytes"
    )
    print("=" * 70)

    try:

        s3.upload_fileobj(
            io.BytesIO(file_bytes),
            AWS_BUCKET_NAME,
            s3_key,
            ExtraArgs={
                "ContentType": "text/csv"
            }
        )

        print(
            "S3 upload successful."
        )

    except (BotoCoreError, ClientError) as error:

        db.session.rollback()

        print("=" * 70)
        print("AWS S3 UPLOAD ERROR")
        print("=" * 70)
        print(
            f"Error type: {type(error).__name__}"
        )
        print(
            f"Error message: {str(error)}"
        )
        traceback.print_exc()
        print("=" * 70)

        flash(
            f"AWS S3 upload failed: {error}",
            "danger"
        )

        return redirect(
            url_for("upload")
        )

    except Exception as error:

        db.session.rollback()

        print("=" * 70)
        print("S3 GENERAL ERROR")
        print("=" * 70)
        print(
            f"Error type: {type(error).__name__}"
        )
        print(
            f"Error message: {str(error)}"
        )
        traceback.print_exc()
        print("=" * 70)

        flash(
            f"Unable to upload CSV file: {error}",
            "danger"
        )

        return redirect(
            url_for("upload")
        )

    # ========================================================
    # SAVE DATABASE RECORDS
    # ========================================================

    try:

        # ----------------------------------------------------
        # Add all unique records
        # ----------------------------------------------------

        for record in records_to_add:

            db.session.add(
                record
            )

        # ----------------------------------------------------
        # Create upload batch
        # ----------------------------------------------------

        batch = UploadBatch(
            user_id=current_user.id,
            filename=filename,
            file_hash=file_hash,
            total_rows=total_rows,
            unique_rows=unique_rows,
            duplicate_rows=duplicate_rows,
            invalid_rows=invalid_rows
        )

        db.session.add(
            batch
        )

        # ----------------------------------------------------
        # Commit
        # ----------------------------------------------------

        db.session.commit()

    except Exception as error:

        db.session.rollback()

        # ----------------------------------------------------
        # Try to remove S3 file if database save fails
        # ----------------------------------------------------

        try:

            s3.delete_object(
                Bucket=AWS_BUCKET_NAME,
                Key=s3_key
            )

            print(
                "S3 file deleted because database save failed."
            )

        except Exception as cleanup_error:

            print(
                "Unable to remove S3 file after database error:"
            )

            print(
                cleanup_error
            )

        print("=" * 70)
        print("DATABASE SAVE ERROR")
        print("=" * 70)
        print(
            f"Error type: {type(error).__name__}"
        )
        print(
            f"Error message: {str(error)}"
        )
        traceback.print_exc()
        print("=" * 70)

        flash(
            f"Unable to save uploaded data: {error}",
            "danger"
        )

        return redirect(
            url_for("upload")
        )

    # ========================================================
    # SUCCESS
    # ========================================================

    flash(
        f"Upload complete! "
        f"{unique_rows} unique records saved, "
        f"{duplicate_rows} duplicates prevented, "
        f"{invalid_rows} invalid rows rejected. "
        f"The original CSV file was uploaded to AWS S3.",
        "success"
    )

    return redirect(
        url_for("upload")
    )


# ============================================================
# RECORDS
# ============================================================

@app.route("/records")
@login_required
def records():

    records_from_db = DataRecord.query.filter_by(
        user_id=current_user.id
    ).order_by(
        DataRecord.created_at.desc()
    ).all()

    records = []

    for record in records_from_db:

        try:

            record_data = json.loads(
                record.data_json
            )

        except Exception:

            record_data = {}

        records.append(
            {
                "record": record,
                "data": record_data
            }
        )

    return render_template(
        "records.html",
        records=records
    )


# ============================================================
# DELETE RECORD
# ============================================================

@app.route(
    "/delete-record/<int:record_id>",
    methods=["POST"]
)
@login_required
def delete_record(record_id):

    record = DataRecord.query.filter_by(
        id=record_id,
        user_id=current_user.id
    ).first_or_404()

    try:

        db.session.delete(
            record
        )

        db.session.commit()

        flash(
            "Record deleted successfully.",
            "success"
        )

    except Exception as error:

        db.session.rollback()

        flash(
            f"Unable to delete record: {error}",
            "danger"
        )

    return redirect(
        url_for("records")
    )


# ============================================================
# FILE TOO LARGE
# ============================================================

@app.errorhandler(413)
def file_too_large(error):

    flash(
        "The uploaded file is too large. "
        "Maximum size is 10 MB.",
        "danger"
    )

    return redirect(
        url_for("upload")
    )


# ============================================================
# GENERAL SERVER ERROR
# ============================================================

@app.errorhandler(500)
def internal_server_error(error):

    try:

        db.session.rollback()

    except Exception:

        pass

    print("=" * 70)
    print("INTERNAL SERVER ERROR")
    print("=" * 70)
    traceback.print_exc()
    print("=" * 70)

    flash(
        "An unexpected server error occurred.",
        "danger"
    )

    return redirect(
        url_for("index")
    )


# ============================================================
# RUN APPLICATION
# ============================================================

if __name__ == "__main__":

    app.run(
        debug=True,
        host="127.0.0.1",
        port=5000
    )