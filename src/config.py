"""Connection settings and a safe way to open the demo database.

The connection string is read from the MONGODB_URI environment variable so that
no username or password is ever written into a source file.
"""
import os
import sys
from pathlib import Path

from pymongo import MongoClient
from pymongo.errors import ConfigurationError, OperationFailure, ServerSelectionTimeoutError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "professor_package" / "data"
RESULTS_DIR = PROJECT_ROOT / "results"

# A dedicated, disposable database. The scripts never touch any other database.
DB_NAME = os.environ.get("GEOFENCE_DB", "ohio_geofence_demo")
PROTECTED_DATABASES = {"admin", "config", "local", "imdb", "pets", "pets_demo", "geospatial_demo"}

ADDRESSES = "addresses"
BOUNDARIES = "boundaries"
CLASSIFICATIONS = "classifications"

URI_HELP = """
No MongoDB connection settings were found.

Easiest: in VS Code use Terminal > Run Task > "3. Run the full project",
which asks for the server and password.

Or set MONGODB_URI in this terminal first:
Bash (Codespaces):   source scripts/connect.sh
PowerShell (local):  . .\\scripts\\connect.ps1

Both scripts ask for the password without echoing it and build the
connection string for the Chapter 16 server on 127.0.0.1:27117.
"""


def _make_client(timeout_ms):
    """Build a client from MONGODB_URI, or from MONGO_HOST/PORT/USER/PASSWORD.

    The second form is what the VS Code tasks use: each value comes from its
    own prompt, so a password with special characters needs no URL encoding.
    """
    uri = os.environ.get("MONGODB_URI")
    if uri:
        return MongoClient(uri, serverSelectionTimeoutMS=timeout_ms)
    host = os.environ.get("MONGO_HOST")
    if not host:
        sys.exit(URI_HELP)
    port = int(os.environ.get("MONGO_PORT") or 27017)
    user = os.environ.get("MONGO_USER") or None
    password = os.environ.get("MONGO_PASSWORD") or None
    options = {"username": user, "password": password, "authSource": "admin"} if user else {}
    return MongoClient(host, port, directConnection=True, serverSelectionTimeoutMS=timeout_ms, **options)


def get_client(timeout_ms=5000):
    """Return a connected MongoClient, or stop with a readable message."""
    try:
        client = _make_client(timeout_ms)
        client.admin.command("ping")
    except ServerSelectionTimeoutError:
        sys.exit("Could not reach the MongoDB server. Is it running?\n"
                 "  Windows: open Services and start 'MongoDB Server', or check the port you chose.\n"
                 "  Codespace: in the Chapter 16 folder run: python server.py status")
    except OperationFailure as error:
        sys.exit(f"MongoDB refused the login: {error.details.get('errmsg', error)}. "
                 "Check the username and password in MONGODB_URI.")
    except ConfigurationError as error:
        sys.exit(f"MONGODB_URI is not a valid connection string: {error}")
    return client


def get_database(client):
    """Return the project database after checking that it is not a protected one."""
    if DB_NAME in PROTECTED_DATABASES:
        sys.exit(f"Refusing to use database '{DB_NAME}': it belongs to another exercise.")
    return client[DB_NAME]
