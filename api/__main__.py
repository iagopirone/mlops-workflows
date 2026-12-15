"""Start the API on MongoDB: ``python -m api --mongo-url ... --database ...``."""

import argparse

import uvicorn
from pymongo import MongoClient

from api.app import create_app
from api.mongo import MongoExecutionRepository, MongoPipelineRepository


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mongo-url", default="mongodb://localhost:27017")
    parser.add_argument("--database", default="mlops_workflows")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    database = MongoClient(args.mongo_url)[args.database]
    app = create_app(
        MongoPipelineRepository(database["pipelines"]),
        MongoExecutionRepository(database["executions"]),
    )
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
