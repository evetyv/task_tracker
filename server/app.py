"""HTTP-сервер трекера задач: приём синхронизаций от клиентов.

Эндпоинты:
  GET  /health    
  POST /register  — регистрация пользователя (первый запрос)
  POST /sync      — приём пачки записей от клиента
"""

import os

from flask import Flask, jsonify, request

import server_db

app = Flask(__name__)
app.json.ensure_ascii = False


from analytics_api import analytics_bp
app.register_blueprint(analytics_bp)


@app.route("/health")
def health():
    return jsonify(status="ok")


@app.route("/register", methods=["POST"])
def register():
    data = request.get_json(force=True, silent=True) or {}
    if not data or not str(data.get("user_name", "")).strip():
        return jsonify(error="Не указано имя пользователя"), 400

    user_name = str(data["user_name"]).strip()
    already = server_db.user_exists(user_name)
    server_db.register_user(user_name)

    return jsonify(
        status="ok",
        user=user_name,
        message=("уже зарегистрирован" if already else "зарегистрирован"),
    )


@app.route("/sync", methods=["POST"])
def sync():
    data = request.get_json(silent=True)
    if not data:
        return jsonify(error="Ожидается JSON"), 400

    user_name = str(data.get("user_name", "")).strip()
    if not user_name:
        return jsonify(error="Не указано имя пользователя"), 400

    records = data.get("records")
    if not isinstance(records, list):
        return jsonify(error="Ожидается список records"), 400

    required = ("local_id", "project", "description", "date", "updated_at", "status")
    clean = []
    for i, rec in enumerate(records):
        if not isinstance(rec, dict):
            return jsonify(error=f"Запись #{i}: не объект"), 400
        missing = [k for k in required if k not in rec]
        if missing:
            return jsonify(
                error=f"Запись #{i}: нет полей {', '.join(missing)}"
            ), 400
        clean.append(
            {
                "local_id": rec["local_id"],
                "project": str(rec["project"]).strip(),
                "description": str(rec["description"]).strip(),
                "date": str(rec["date"]).strip(),
                "updated_at": str(rec["updated_at"]).strip(),
                "status": str(rec.get("status")).strip(),

            }
        )
    
    if not server_db.user_exists(user_name):
        server_db.register_user(user_name)

    accepted = server_db.upsert_entries(user_name, clean)
    return jsonify(status="ok", accepted=accepted)


if __name__ == "__main__":
    server_db.init_db()
    # from reports import start_scheduler
    # start_scheduler()
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port)


