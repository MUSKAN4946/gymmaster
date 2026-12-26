import os, secrets
import calendar
from datetime import date, datetime, timedelta, timezone
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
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


EXERCISES = ["Bench Press", "Squat", "Deadlift", "Shoulder Press", "Bicep Curl",
             "Tricep Pushdown", "Lat Pulldown", "Leg Press", "Push Up", "Plank"]


class Workout(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    exercise = db.Column(db.String(60), nullable=False)
    sets = db.Column(db.Integer, nullable=False)
    reps = db.Column(db.Integer, nullable=False)
    weight = db.Column(db.Float, nullable=False)
    day = db.Column(db.Date, nullable=False)


def today_india():
    return (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date()



class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    day = db.Column(db.Date, nullable=False)
    __table_args__ = (db.UniqueConstraint("user_id", "day"),)


def attended_days():
    return {a.day for a in Attendance.query.filter_by(user_id=current_user.id)}


def get_streak(days):
    day = today_india()
    if day not in days:
        day -= timedelta(days=1)
    count = 0
    while day in days:
        count += 1
        day -= timedelta(days=1)
    return count


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def new_code(user):
    code = secrets.token_hex(4).upper()
    user.recovery = generate_password_hash(code)
    flash(f"Recovery code: {code} (Save it now, it will not be shown again)", "info")


@app.route("/")
def home():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return render_template("index.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]
        if not name or not email or len(password) < 6:
            flash("Fill in all details. Password needs 6+ characters., password 6+ characters.", "error")
        elif User.query.filter_by(email=email).first():
            flash("This email is already registered.", "error")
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
        flash("Incorrect email or password.", "error")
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
        flash("Incorrect email or recovery code.", "error")
    return render_template("auth.html", mode="forgot")


def my_workouts():
    return Workout.query.filter_by(user_id=current_user.id).order_by(Workout.day.desc(), Workout.id.desc()).all()


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", total=len(my_workouts()), streak=get_streak(attended_days()))


@app.route("/progress")
@login_required
def progress():
    items = my_workouts()
    week = [today_india() - timedelta(days=i) for i in range(6, -1, -1)]
    volume = [sum(w.sets * w.reps * w.weight for w in items if w.day == d) for d in week]
    by_exercise = {}
    for w in items:
        by_exercise[w.exercise] = by_exercise.get(w.exercise, 0) + w.sets
    return render_template("progress.html", recent=items[:5], labels=[d.strftime("%a") for d in week],
                           volume=volume, names=list(by_exercise), sets=list(by_exercise.values()))


@app.route("/workouts", methods=["GET", "POST"])
@login_required
def workouts():
    if request.method == "POST":
        exercise = request.form.get("exercise")
        sets = request.form.get("sets", type=int)
        reps = request.form.get("reps", type=int)
        weight = request.form.get("weight", type=float)
        try:
            day = date.fromisoformat(request.form.get("day", ""))
        except ValueError:
            day = None
        if (exercise in EXERCISES and sets and 0 < sets <= 20 and reps and 0 < reps <= 200
                and weight is not None and 0 <= weight <= 500 and day and day <= today_india()):
            db.session.add(Workout(user_id=current_user.id, exercise=exercise,
                                   sets=sets, reps=reps, weight=weight, day=day))
            db.session.commit()
            flash("Workout saved.", "info")
        else:
            flash("Please enter valid workout details.", "error")
        return redirect(url_for("workouts"))
    items = Workout.query.filter_by(user_id=current_user.id).order_by(Workout.day.desc(), Workout.id.desc()).all()
    return render_template("workouts.html", items=items, exercises=EXERCISES, today=today_india())


@app.route("/workouts/<int:item_id>/delete", methods=["POST"])
@login_required
def delete_workout(item_id):
    item = Workout.query.filter_by(id=item_id, user_id=current_user.id).first_or_404()
    db.session.delete(item)
    db.session.commit()
    flash("Workout deleted.", "info")
    return redirect(url_for("workouts"))



@app.route("/attendance", methods=["GET", "POST"])
@login_required
def attendance():
    today = today_india()
    if request.method == "POST":
        entry = Attendance.query.filter_by(user_id=current_user.id, day=today).first()
        if entry:
            db.session.delete(entry)
        else:
            db.session.add(Attendance(user_id=current_user.id, day=today))
        db.session.commit()
        return redirect(url_for("attendance"))
    days = attended_days()
    return render_template("attendance.html", today=today, streak=get_streak(days),
                           weeks=calendar.monthcalendar(today.year, today.month),
                           present={d.day for d in days if (d.year, d.month) == (today.year, today.month)})



MEALS = {
    "veg": [("Breakfast", "Poha or oats, milk, one fruit"), ("Lunch", "Roti, dal, sabzi, curd, salad"),
            ("Snack", "Roasted chana and buttermilk"), ("Dinner", "Rice or roti, paneer or soya, vegetables")],
    "nonveg": [("Breakfast", "Eggs, toast, one fruit"), ("Lunch", "Roti, chicken curry, curd, salad"),
               ("Snack", "Roasted chana and buttermilk"), ("Dinner", "Rice, fish or dal, vegetables")],
}


@app.route("/health", methods=["GET", "POST"])
@login_required
def health():
    result = None
    if request.method == "POST":
        f = request.form
        age = f.get("age", type=int)
        height = f.get("height", type=float)
        weight = f.get("weight", type=float)
        if age and height and weight and 18 <= age <= 80 and 120 <= height <= 220 and 35 <= weight <= 250:
            bmi = weight / (height / 100) ** 2
            bmr = 10 * weight + 6.25 * height - 5 * age + (5 if f.get("gender") == "male" else -161)
            factor = {"light": 1.375, "moderate": 1.55, "active": 1.725}.get(f.get("activity"), 1.375)
            goal = f.get("goal")
            if goal == "lose" and bmi < 18.5:
                goal = "maintain"
                flash("Your BMI is already low, so this shows maintenance calories.", "info")
            change = {"lose": -300, "gain": 300}.get(goal, 0)
            category = ("Underweight" if bmi < 18.5 else "Normal" if bmi < 25
                        else "Overweight" if bmi < 30 else "Obese")
            result = {"bmi": round(bmi, 1), "category": category,
                      "calories": round(max(bmr * factor + change, bmr)),
                      "meals": MEALS.get(f.get("food"), MEALS["veg"])}
        else:
            flash("Enter valid details. Age must be 18 to 80.", "error")
    return render_template("health.html", result=result)



class Profile(db.Model):
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    target_weight = db.Column(db.Float, nullable=False)
    weekly_goal = db.Column(db.Integer, nullable=False)


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    data = db.session.get(Profile, current_user.id)
    if request.method == "POST":
        target = request.form.get("target_weight", type=float)
        goal = request.form.get("weekly_goal", type=int)
        if target and goal and 35 <= target <= 250 and 1 <= goal <= 7:
            if not data:
                data = Profile(user_id=current_user.id)
                db.session.add(data)
            data.target_weight, data.weekly_goal = target, goal
            db.session.commit()
            flash("Goals saved.", "info")
            return redirect(url_for("profile"))
        flash("Please enter valid goals.", "error")
    monday = today_india() - timedelta(days=today_india().weekday())
    done = len([d for d in attended_days() if d >= monday])
    return render_template("profile.html", data=data, done=done)


with app.app_context():
    db.create_all()



@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("home"))


with app.app_context():
    db.create_all()

if __name__ == "__main__":
    app.run(debug=True)