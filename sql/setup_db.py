import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import load_config
from db.connection import detect_sql_server_driver, initialize_database_from_sql


def main():
    cfg = load_config()
    driver = detect_sql_server_driver(cfg.get("driver", ""))
    print(f"Using ODBC Driver : {driver}")
    print(f"Target Server     : {cfg.get('server')}")
    print(f"Target Database   : {cfg.get('database')}")
    print("Initializing schema and seed data...")
    ok, msg = initialize_database_from_sql(cfg)
    if ok:
        print(f"[SUCCESS] {msg}")
    else:
        print(f"[ERROR] {msg}")
        sys.exit(1)


if __name__ == "__main__":
    main()
