from flask import Flask, render_template

app = Flask(__name__)


@app.route("/")
def home():
    features = [
        ("🏋️", "Workout Log", "Har set aur rep track karo."),
        ("📅", "Attendance", "Apni gym streak banaye rakho."),
        ("📈", "Progress", "Charts mein improvement dekho."),
    ]
    return render_template("index.html", features=features)


if __name__ == "__main__":
    app.run(debug=True)