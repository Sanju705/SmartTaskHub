import os
from datetime import datetime

from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, flash
from flask_sqlalchemy import SQLAlchemy
from flask_socketio import SocketIO
from werkzeug.security import generate_password_hash, check_password_hash
import pandas as pd
import numpy as np

load_dotenv()

app = Flask(__name__, template_folder="templates", static_folder="static")
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret-key")

database_url = os.getenv("DATABASE_URL")
if not database_url:
    raise RuntimeError(
        "DATABASE_URL is not set. Copy .env.example to .env and set DATABASE_URL for PostgreSQL."
    )

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    tasks = db.relationship("Task", backref="owner", lazy=True)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Task(db.Model):
    __tablename__ = "tasks"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    priority = db.Column(db.String(20), nullable=False, default="Medium")
    status = db.Column(db.String(20), nullable=False, default="Pending")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    def as_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "priority": self.priority,
            "status": self.status,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S"),
        }


def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return User.query.get(user_id)


def analytics_summary(tasks):
    data = [task.as_dict() for task in tasks]
    if not data:
        return {
            "total_tasks": 0,
            "completed_tasks": 0,
            "pending_tasks": 0,
            "completion_percentage": 0,
        }

    df = pd.DataFrame(data)
    total = len(df)
    completed = int((df["status"] == "Completed").sum())
    pending = int(total - completed)
    percent = int(np.round((completed / total) * 100, 0)) if total else 0
    return {
        "total_tasks": total,
        "completed_tasks": completed,
        "pending_tasks": pending,
        "completion_percentage": percent,
    }


@app.route("/")
def index():
    user = get_current_user()
    if not user:
        return redirect(url_for("login"))

    tasks = Task.query.filter_by(user_id=user.id).order_by(Task.created_at.desc()).all()
    summary = analytics_summary(tasks)
    return render_template("index.html", user=user, tasks=tasks, summary=summary)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not username or not email or not password:
            flash("Please fill in all fields.", "error")
            return redirect(url_for("register"))

        if User.query.filter((User.username == username) | (User.email == email)).first():
            flash("Username or email already in use.", "error")
            return redirect(url_for("register"))

        user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password),
        )
        db.session.add(user)
        db.session.commit()
        flash("Registration successful. Please log in.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email_or_username = request.form.get("email_or_username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter(
            (User.email == email_or_username.lower()) | (User.username == email_or_username)
        ).first()
        if not user or not user.check_password(password):
            flash("Invalid login credentials.", "error")
            return redirect(url_for("login"))

        session["user_id"] = user.id
        return redirect(url_for("index"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/api/tasks", methods=["GET", "POST"])
def api_tasks():
    user = get_current_user()
    if not user:
        return jsonify({"error": "Authentication required."}), 401

    if request.method == "GET":
        tasks = Task.query.filter_by(user_id=user.id).order_by(Task.created_at.desc()).all()
        return jsonify([task.as_dict() for task in tasks])

    data = request.get_json() or {}
    title = data.get("title", "").strip()
    if not title:
        return jsonify({"error": "Task title is required."}), 400

    task = Task(
        title=title,
        description=data.get("description", "").strip(),
        priority=data.get("priority", "Medium"),
        status=data.get("status", "Pending"),
        user_id=user.id,
    )
    db.session.add(task)
    db.session.commit()
    socketio.emit("task_update", {"action": "created", "task": task.as_dict()}, broadcast=True)
    return jsonify(task.as_dict()), 201


@app.route("/api/tasks/<int:task_id>", methods=["PUT", "DELETE"])
def api_task(task_id):
    user = get_current_user()
    if not user:
        return jsonify({"error": "Authentication required."}), 401

    task = Task.query.filter_by(id=task_id, user_id=user.id).first()
    if not task:
        return jsonify({"error": "Task not found."}), 404

    if request.method == "DELETE":
        db.session.delete(task)
        db.session.commit()
        socketio.emit("task_update", {"action": "deleted", "task": {"id": task_id}}, broadcast=True)
        return jsonify({"message": "Task deleted."})

    data = request.get_json() or {}
    task.title = data.get("title", task.title).strip()
    task.description = data.get("description", task.description).strip()
    task.priority = data.get("priority", task.priority)
    task.status = data.get("status", task.status)
    db.session.commit()
    socketio.emit("task_update", {"action": "updated", "task": task.as_dict()}, broadcast=True)
    return jsonify(task.as_dict())


@app.route("/api/analytics")
def api_analytics():
    user = get_current_user()
    if not user:
        return jsonify({"error": "Authentication required."}), 401

    tasks = Task.query.filter_by(user_id=user.id).all()
    return jsonify(analytics_summary(tasks))


@app.errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404


with app.app_context():
    try:
        db.create_all()
    except Exception as exc:
        raise RuntimeError(
            "Unable to connect to PostgreSQL. Verify DATABASE_URL in your environment or .env file."
        ) from exc


if __name__ == "__main__":
    socketio.run(app, debug=True, host="0.0.0.0", port=5000)
