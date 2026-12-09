from flask import Flask, render_template, request, jsonify
from datetime import datetime, timedelta

app = Flask(__name__)

GRACE_DAYS = 8      # days allowed after plan expiry
MAX_CALLS = 3       # emergency calls allowed
MAX_MINUTES = 3     # max length of each call

users = {}          # demo database (in memory)


def get_user(phone):
    return users.setdefault(phone, {
        "plan_active": False,
        "activated_on": None,
        "calls": []
    })


def build_status(phone):
    u = get_user(phone)
    if u["plan_active"]:
        return {"state": "ACTIVE", "message": "Your plan is active. Normal calling works."}

    if u["activated_on"] is None:
        return {"state": "EXPIRED",
                "message": "Plan expired. You can activate Emergency Calls.",
                "can_activate": True}

    days_used = (datetime.now() - u["activated_on"]).days
    days_left = GRACE_DAYS - days_used
    calls_left = MAX_CALLS - len(u["calls"])

    if days_left <= 0 or calls_left <= 0:
        return {"state": "ENDED",
                "message": "Emergency period ended. Please recharge.",
                "days_left": max(days_left, 0), "calls_left": max(calls_left, 0)}

    return {"state": "EMERGENCY",
            "message": "Emergency Calls active.",
            "days_left": days_left, "calls_left": calls_left,
            "max_minutes": MAX_MINUTES, "calls": u["calls"]}


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/status")
def status():
    return jsonify(build_status(request.args["phone"]))


@app.route("/api/activate", methods=["POST"])
def activate():
    phone = request.json["phone"]
    u = get_user(phone)
    if u["plan_active"]:
        return jsonify({"error": "Plan is already active."}), 400
    if u["activated_on"] is not None:
        return jsonify({"error": "Already activated once."}), 400
    u["activated_on"] = datetime.now()
    return jsonify(build_status(phone))


@app.route("/api/call", methods=["POST"])
def call():
    phone, to = request.json["phone"], request.json["to"]
    s = build_status(phone)
    if s["state"] != "EMERGENCY":
        return jsonify({"error": "No emergency calls available."}), 400
    get_user(phone)["calls"].append(
        {"to": to, "time": datetime.now().strftime("%d-%b %H:%M")})
    return jsonify(build_status(phone))


@app.route("/api/recharge", methods=["POST"])
def recharge():
    phone = request.json["phone"]
    u = get_user(phone)
    u.update({"plan_active": True, "activated_on": None, "calls": []})
    return jsonify(build_status(phone))


@app.route("/api/expire", methods=["POST"])
def expire():
    phone = request.json["phone"]
    users[phone] = {"plan_active": False, "activated_on": None, "calls": []}
    return jsonify(build_status(phone))


if __name__ == "__main__":
    app.run(debug=True)