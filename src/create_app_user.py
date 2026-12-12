"""Stage 2 (optional but recommended): create a least-privilege login for this project.

The Chapter 16 siteAdmin account has the root role. This script uses it once to
create geofenceApp, which can read, write and build indexes only in
ohio_geofence_demo. After that, the project runs as geofenceApp.

Run from the project root:  python src/create_app_user.py
Passwords are typed at hidden prompts (or read from MONGO_ADMIN_PASSWORD and
MONGO_APP_PASSWORD) and are never written to disk.
"""
import getpass
import os
import sys

from pymongo import MongoClient
from pymongo.errors import OperationFailure, ServerSelectionTimeoutError

from geofence.config import DB_NAME

HOST = os.environ.get("MONGO_HOST", "127.0.0.1")
PORT = int(os.environ.get("MONGO_PORT", "27117"))
ADMIN_USER = os.environ.get("MONGO_ADMIN_USER", "siteAdmin")
APP_USER = "geofenceApp"


def secret(env_name, prompt):
    value = os.environ.get(env_name) or getpass.getpass(prompt)
    if not value:
        sys.exit("A nonempty password is required.")
    return value


def main():
    admin_password = secret("MONGO_ADMIN_PASSWORD", f"{ADMIN_USER} password: ")
    app_password = secret("MONGO_APP_PASSWORD", f"New password for {APP_USER}: ")
    try:
        # Separate username/password arguments avoid URL-encoding mistakes.
        client = MongoClient(HOST, PORT, username=ADMIN_USER, password=admin_password,
                             authSource="admin", directConnection=True, serverSelectionTimeoutMS=5000)
        client.admin.command("ping")
        existing = client.admin.command("usersInfo", APP_USER)["users"]
        roles = [{"role": "readWrite", "db": DB_NAME}]
        if existing:
            client.admin.command("updateUser", APP_USER, pwd=app_password, roles=roles)
            print(f"Updated {APP_USER}: readWrite on {DB_NAME} only.")
        else:
            client.admin.command("createUser", APP_USER, pwd=app_password, roles=roles)
            print(f"Created {APP_USER}: readWrite on {DB_NAME} only.")
        client.close()
    except ServerSelectionTimeoutError:
        sys.exit(f"No MongoDB server on {HOST}:{PORT}. Start the Chapter 16 server first.")
    except OperationFailure as error:
        sys.exit(f"MongoDB refused the request: {error.details.get('errmsg', error)}")

    # Prove the new account works and is limited to the project database.
    with MongoClient(HOST, PORT, username=APP_USER, password=app_password, authSource="admin",
                     directConnection=True, serverSelectionTimeoutMS=5000) as app_client:
        app_client[DB_NAME].list_collection_names()
        print(f"{APP_USER} can open {DB_NAME}.")
        try:
            app_client["imdb"].list_collection_names()
            print("WARNING: geofenceApp can also read imdb; check its roles.")
        except OperationFailure:
            print(f"{APP_USER} is refused on imdb, as intended.")
    print("Next: source scripts/connect.sh   (username geofenceApp)")


if __name__ == "__main__":
    main()
