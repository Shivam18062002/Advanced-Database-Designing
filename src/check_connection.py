"""Stage 2: confirm that this terminal can reach and log in to MongoDB.

Run from the project root after setting MONGODB_URI:  python src/check_connection.py
"""
from geofence.config import DB_NAME, get_client, get_database
from geofence.report import Report


def main():
    report = Report("connection_check.txt")
    client = get_client()
    info = client.admin.command("buildInfo")
    status = client.admin.command("connectionStatus")
    users = status["authInfo"]["authenticatedUsers"]
    report.heading("Connection check")
    report.line(f"ping: ok")
    report.line(f"MongoDB server version: {info['version']}")
    report.line(f"Authenticated as: {[u['user'] + '@' + u['db'] for u in users] or 'nobody (no authentication)'}")
    db = get_database(client)
    report.line(f"Project database: {DB_NAME}")
    report.line(f"Collections now: {sorted(db.list_collection_names()) or 'none yet'}")
    report.save()
    client.close()


if __name__ == "__main__":
    main()
