from flask import Flask, render_template, request, jsonify
from datetime import datetime
from collections import Counter

app = Flask(__name__)

GRACE_DAYS = 8
MAX_TOTAL_MINUTES = 6
MAX_CONTACTS = 20
ALWAYS_ALLOWED = ("112", "108")

users = {}  # demo database (in memory)


def get_user(phone):
    return users.setdefault(phone, {
        "plan_active": False,
        "activated_on": None,
        "calls": [],
        "contacts": []   # each item: {"name": ..., "number": ...}
    })


def minutes_used(u):
    return sum(c["minutes"] for c in u["calls"])


def build_status(phone):
    u = get_user(phone)
    base = {"contacts": u["contacts"]}

    if u["plan_active"]:
        return {**base, "state": "ACTIVE"}

    if u["activated_on"] is None:
        return {**base, "state": "EXPIRED"}

    days_left = GRACE_DAYS - (datetime.now() - u["activated_on"]).days
    minutes_left = MAX_TOTAL_MINUTES - minutes_used(u)

    if days_left <= 0 or minutes_left <= 0:
        return {**base, "state": "ENDED",
                "days_left": max(days_left, 0),
                "minutes_left": max(minutes_left, 0),
                "calls": u["calls"]}

    return {**base, "state": "EMERGENCY",
            "days_left": days_left,
            "minutes_left": minutes_left,
            "calls": u["calls"]}


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/admin")
def admin():
    return render_template("admin.html")


@app.route("/api/status")
def status():
    return jsonify(build_status(request.args["phone"]))


@app.route("/api/contacts/add", methods=["POST"])
def add_contact():
    phone = request.json["phone"]
    name = request.json.get("name", "").strip()
    number = request.json.get("number", "").strip()
    u = get_user(phone)

    if not name:
        return jsonify({"error": "BAD_NAME"}), 400
    if not number.isdigit() or len(number) != 10:
        return jsonify({"error": "BAD_NUMBER"}), 400
    if len(u["contacts"]) >= MAX_CONTACTS:
        return jsonify({"error": "TOO_MANY"}), 400

    u["contacts"] = [c for c in u["contacts"] if c["number"] != number]
    u["contacts"].append({"name": name[:30], "number": number})
    return jsonify({**build_status(phone), "note": "CONTACT_ADDED"})


@app.route("/api/contacts/delete", methods=["POST"])
def delete_contact():
    phone = request.json["phone"]
    number = request.json.get("number", "")
    u = get_user(phone)
    u["contacts"] = [c for c in u["contacts"] if c["number"] != number]
    return jsonify({**build_status(phone), "note": "CONTACT_REMOVED"})


@app.route("/api/activate", methods=["POST"])
def activate():
    phone = request.json["phone"]
    u = get_user(phone)
    if u["plan_active"]:
        return jsonify({"error": "ALREADY_ACTIVE"}), 400
    if u["activated_on"] is not None:
        return jsonify({"error": "ALREADY_USED"}), 400
    u["activated_on"] = datetime.now()
    return jsonify(build_status(phone))


@app.route("/api/call", methods=["POST"])
def call():
    phone = request.json["phone"]
    to = request.json.get("to", "").strip()
    reason = request.json.get("reason", "other")
    try:
        minutes = int(request.json.get("minutes", 1))
    except (ValueError, TypeError):
        minutes = 0

    s = build_status(phone)
    u = get_user(phone)

    if s["state"] != "EMERGENCY":
        return jsonify({"error": "NO_CALLS"}), 400

    saved = [c["number"] for c in u["contacts"]]
    if to not in saved and to not in ALWAYS_ALLOWED:
        return jsonify({"error": "NOT_IN_CONTACTS"}), 400
    if minutes < 1:
        return jsonify({"error": "BAD_MINUTES"}), 400
    if minutes > s["minutes_left"]:
        return jsonify({"error": "TOO_LONG"}), 400

    name = next((c["name"] for c in u["contacts"] if c["number"] == to), to)
    u["calls"].append({
        "to": to,
        "name": name,
        "reason": reason,
        "minutes": minutes,
        "time": datetime.now().strftime("%d-%b %H:%M")
    })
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
    u = get_user(phone)
    u.update({"plan_active": False, "activated_on": None, "calls": []})
    return jsonify(build_status(phone))


@app.route("/api/admin")
def admin_data():
    reasons = Counter()
    total_calls = 0
    rows = []
    for phone, u in users.items():
        total_calls += len(u["calls"])
        for c in u["calls"]:
            reasons[c["reason"]] += 1
        masked = phone[:2] + "XXXXXX" + phone[-2:] if len(phone) > 4 else phone
        rows.append({"phone": masked,
                     "activated": u["activated_on"] is not None,
                     "calls_used": len(u["calls"]),
                     "contacts": len(u["contacts"])})
    return jsonify({
        "total_users": len(users),
        "activated": sum(1 for u in users.values() if u["activated_on"] is not None),
        "total_calls": total_calls,
        "reasons": dict(reasons),
        "users": rows
    })


if __name__ == "__main__":
    app.run(debug=True)