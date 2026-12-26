import os, secrets
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required
from flask_wtf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-key")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///gym.db")
db = SQLAlchemy(app)
CSRFProtect(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(256), nullable=False)
    recovery = db.Column(db.String(256), nullable=False)


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def new_code(user):
    code = secrets.token_hex(4).upper()
    user.recovery = generate_password_hash(code)
    flash(f"Recovery code: {code} (ise abhi likh lo, dobara nahi dikhega)", "info")


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        if not name or not email or len(password) < 6:
            flash("Saari details bharo, password 6+ characters.", "error")
        elif User.query.filter_by(email=email).first():
            flash("Ye email pehle se registered hai.", "error")
        else:
            user = User(name=name, email=email, password=generate_password_hash(password))
            new_code(user)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            return redirect(url_for("dashboard"))
    return render_template("auth.html", mode="signup")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = User.query.filter_by(email=request.form["email"].strip().lower()).first()
        if user and check_password_hash(user.password, request.form["password"]):
            login_user(user, remember="remember" in request.form)
            return redirect(url_for("dashboard"))
        flash("Email ya password galat hai.", "error")
    return render_template("auth.html", mode="login")


@app.route("/forgot", methods=["GET", "POST"])
def forgot():
    if request.method == "POST":
        user = User.query.filter_by(email=request.form["email"].strip().lower()).first()
        code = request.form["code"].strip().upper()
        password = request.form["password"]
        if user and len(password) >= 6 and check_password_hash(user.recovery, code):
            user.password = generate_password_hash(password)
            new_code(user)
            db.session.commit()
            return redirect(url_for("login"))
        flash("Email ya recovery code galat hai.", "error")
    return render_template("auth.html", mode="forgot")


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("home"))


with app.app_context():
    db.create_all()

if __name__ == "__main__":
    app.run(debug=True)