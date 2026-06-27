import psycopg
from config.settings import get_settings
from pathlib import Path

def run_migration():
    dsn = get_settings().database_dsn
    migration_file = Path("db/init.sql")

    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            if migration_file.exists():
                print(f"Applying migration: {migration_file}")
                sql = migration_file.read_text(encoding="utf-8")
                cur.execute(sql)
            else:
                print(f"Migration file not found: {migration_file}")
        conn.commit()
    print("Migrations applied successfully.")

if __name__ == "__main__":
    run_migration()

