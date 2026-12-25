"""
Runs dbt, which decides who is clearly better (see transform/models) and tests
every step. If a test fails, the pipeline stops and the dashboard isn't touched.
"""
import os
import subprocess
import tempfile
from pathlib import Path

from psycopg.conninfo import conninfo_to_dict

PROJECT = Path(__file__).parent.parent / "transform"


class TransformFailed(Exception):
    pass


def build(database_url: str) -> None:
    database = conninfo_to_dict(database_url)
    scratch = Path(tempfile.gettempdir()) / "gait-dbt"
    settings = {
        "GAIT_DB_HOST": database["host"],
        "GAIT_DB_PORT": str(database.get("port", 5432)),
        "GAIT_DB_USER": database["user"],
        "GAIT_DB_NAME": database["dbname"],
        "GAIT_DB_SSLMODE": database.get("sslmode", "prefer"),
        "DBT_ENV_SECRET_GAIT_PASSWORD": database.get("password", ""),     # dbt hides names that start this way
        "DBT_TARGET_PATH": str(scratch / "target"),
        "DBT_LOG_PATH": str(scratch / "logs"),
    }
    command = ["dbt", "--no-version-check", "--no-use-colors", "build", "--project-dir", str(PROJECT), "--profiles-dir", str(PROJECT)]
    result = subprocess.run(command, env={**os.environ, **settings}, capture_output=True, text=True)
    lines = result.stdout.strip().splitlines()
    if result.returncode:
        cause = [line for line in lines if " SKIP " not in line and " PASS " not in line]     # or they bury the cause
        raise TransformFailed("dbt stopped, so the dashboard was not changed:\n" + "\n".join(cause[-40:]) + result.stderr[-2000:])
    print(lines[-1] if lines else "dbt finished")
