from datetime import datetime

from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin


db = SQLAlchemy()


class User(UserMixin, db.Model):

    __tablename__ = "users"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    username = db.Column(
        db.String(100),
        nullable=False
    )

    email = db.Column(
        db.String(150),
        unique=True,
        nullable=False
    )

    password = db.Column(
        db.String(255),
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    records = db.relationship(
        "DataRecord",
        backref="owner",
        lazy=True,
        cascade="all, delete-orphan"
    )

    uploads = db.relationship(
        "UploadBatch",
        backref="owner",
        lazy=True,
        cascade="all, delete-orphan"
    )


class DataRecord(db.Model):

    __tablename__ = "data_records"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    data_json = db.Column(
        db.Text,
        nullable=False
    )

    record_hash = db.Column(
        db.String(64),
        nullable=False
    )

    source_file = db.Column(
        db.String(255),
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    __table_args__ = (
        db.UniqueConstraint(
            "user_id",
            "record_hash",
            name="unique_user_record_hash"
        ),
    )


class UploadBatch(db.Model):

    __tablename__ = "upload_batches"

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    filename = db.Column(
        db.String(255),
        nullable=False
    )

    # SHA-256 hash of the complete uploaded file.
    # This prevents the exact same file from being uploaded again.
    file_hash = db.Column(
        db.String(64),
        nullable=False,
        default=""
    )

    total_rows = db.Column(
        db.Integer,
        default=0
    )

    unique_rows = db.Column(
        db.Integer,
        default=0
    )

    duplicate_rows = db.Column(
        db.Integer,
        default=0
    )

    invalid_rows = db.Column(
        db.Integer,
        default=0
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )