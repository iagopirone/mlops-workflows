"""Start the Pipeline API on MongoDB: ``python -m api.pipelines``.

Uses only the ``pipelines`` collection. Flags: ``--mongo-url``,
``--database``, ``--host``, ``--port`` (default 8001), each defaulting to
``MONGODB_URL``, ``MONGODB_DATABASE``, ``API_HOST`` and ``API_PORT``.
"""

import uvicorn
from pymongo import MongoClient

from api.common import service_arguments
from api.pipelines.app import create_pipeline_app
from api.pipelines.mongo import MongoPipelineRepository

DEFAULT_PORT = 8001


def main() -> None:
    args = service_arguments(__doc__, DEFAULT_PORT)
    database = MongoClient(args.mongo_url)[args.database]
    app = create_pipeline_app(MongoPipelineRepository(database["pipelines"]))
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
