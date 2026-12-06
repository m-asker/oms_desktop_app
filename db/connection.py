import os
import re
import pyodbc
from config import load_config

PREFERRED_DRIVERS = [
    "ODBC Driver 18 for SQL Server",
    "ODBC Driver 17 for SQL Server",
    "ODBC Driver 13 for SQL Server",
    "SQL Server Native Client 11.0",
    "SQL Server",
]


def detect_sql_server_driver(preferred: str = "") -> str:
    installed = pyodbc.drivers()
    if preferred and preferred in installed:
        return preferred
    for drv in PREFERRED_DRIVERS:
        if drv in installed:
            return drv
    for drv in installed:
        if "SQL Server" in drv:
            return drv
    return preferred or "ODBC Driver 17 for SQL Server"


def build_connection_string(cfg: dict | None = None, database_override: str | None = None) -> str:
    cfg = cfg or load_config()
    driver = detect_sql_server_driver(cfg.get("driver", ""))
    server = cfg.get("server", "localhost")
    database = database_override if database_override is not None else cfg.get("database", "OMS_DB")

    parts = [
        f"DRIVER={{{driver}}}",
        f"SERVER={server}",
        f"DATABASE={database}",
    ]
    if cfg.get("trusted_connection", True):
        parts.append("Trusted_Connection=yes")
    else:
        parts.append(f"UID={cfg.get('username', '')}")
        parts.append(f"PWD={cfg.get('password', '')}")

    if "18" in driver or cfg.get("trust_server_certificate", True):
        parts.append("TrustServerCertificate=yes")

    return ";".join(parts) + ";"


def get_connection(cfg: dict | None = None, database_override: str | None = None, autocommit: bool = False):
    conn_str = build_connection_string(cfg=cfg, database_override=database_override)
    return pyodbc.connect(conn_str, autocommit=autocommit, timeout=8)


def test_connection(cfg: dict | None = None) -> tuple[bool, str]:
    try:
        with get_connection(cfg=cfg) as conn:
            cur = conn.cursor()
            cur.execute("SELECT @@SERVERNAME, DB_NAME(), @@VERSION")
            row = cur.fetchone()
            first_line = str(row[2]).splitlines()[0] if row and row[2] else "SQL Server"
            return True, f"Connected to {row[0]} / {row[1]}\n{first_line}"
    except Exception as exc:
        return False, str(exc)


def initialize_database_from_sql(cfg: dict | None = None) -> tuple[bool, str]:
    """Executes sql/schema.sql in batches split by GO to create OMS_DB, tables, and seed data."""
    cfg = cfg or load_config()
    target_db = cfg.get("database", "OMS_DB").strip() or "OMS_DB"
    schema_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "sql",
        "schema.sql",
    )
    if not os.path.exists(schema_path):
        return False, f"Schema script not found: {schema_path}"

    with open(schema_path, "r", encoding="utf-8") as f:
        script = f.read()

    if target_db != "OMS_DB":
        script = script.replace("OMS_DB", target_db)

    batches = [b.strip() for b in re.split(r"(?im)^\s*GO\s*$", script) if b.strip()]
    try:
        with get_connection(cfg=cfg, database_override="master", autocommit=True) as conn:
            cur = conn.cursor()
            for batch in batches:
                cur.execute(batch)
        return True, f"Database '{target_db}' initialized and seeded successfully."
    except Exception as exc:
        return False, str(exc)
