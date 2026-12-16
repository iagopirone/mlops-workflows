"""Start the Execution API on MongoDB: ``python -m api.executions``.

Uses only the ``executions`` collection. Flags: ``--mongo-url``,
``--database``, ``--host``, ``--port`` (default 8002), each defaulting to
``MONGODB_URL``, ``MONGODB_DATABASE``, ``API_HOST`` and ``API_PORT``.
"""

import uvicorn
from pymongo import MongoClient

from api.common import service_arguments
from api.executions.app import create_execution_app
from api.executions.mongo import MongoExecutionRepository

DEFAULT_PORT = 8002


def main() -> None:
    args = service_arguments(__doc__, DEFAULT_PORT)
    database = MongoClient(args.mongo_url)[args.database]
    app = create_execution_app(MongoExecutionRepository(database["executions"]))
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
