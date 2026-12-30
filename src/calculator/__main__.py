"""Entrypoint: `python -m calculator <add|sub|mul|div>`."""

import logging
import os
import sys

import uvicorn

from calculator.app import create_app
from calculator.arithmetic import Operation
from calculator.database import Database, database_from_env
from calculator.logs import configure_logging

PORT = 8080
SHUTDOWN_TIMEOUT_SECONDS = 3


def main(argv: list[str]) -> None:
    valid = ", ".join(operation.value for operation in Operation)
    if len(argv) != 1 or argv[0] not in [operation.value for operation in Operation]:
        sys.exit(f"Expected one argument, the operation: {valid}. Received: {argv}")
    try:
        database: Database | None = database_from_env(os.environ)
    except ValueError as error:
        sys.exit(f"Invalid configuration: {error}")
    configure_logging()
    app = create_app(Operation(argv[0]), database, pod=os.environ.get("HOSTNAME", "unknown"))
    logging.getLogger("calculator").info("Listening on port %d", PORT)
    uvicorn.run(
        app,
        host="0.0.0.0",  # noqa: S104 - pod interface; network policies limit access
        port=PORT,
        log_config=None,
        access_log=False,
        server_header=False,
        timeout_graceful_shutdown=SHUTDOWN_TIMEOUT_SECONDS,
    )


if __name__ == "__main__":
    main(sys.argv[1:])
