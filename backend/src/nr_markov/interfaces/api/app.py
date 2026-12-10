import collections.abc
import contextlib

import fastapi

from nr_markov.app import load_settings
from nr_markov.integrations.dynamo_db import DynamoDBClient
from nr_markov.integrations.network_rail import NetworkRailStaticClient
from nr_markov.integrations.s3 import S3Client

from . import router


settings = load_settings()


@contextlib.asynccontextmanager
async def lifespan(app: fastapi.FastAPI) -> collections.abc.AsyncGenerator[None]: 
    app.state.network_rail_static_client = NetworkRailStaticClient(settings.username, settings.password)
    await app.state.network_rail_static_client.startup()

    app.state.s3_client = S3Client(settings.s3_bucket)
    app.state.dynamo_db_client = DynamoDBClient(settings.dynamodb_table)

    yield

    await app.state.network_rail_static_client.shutdown()
    app.state.s3_client = None
    app.state.dynamo_db_client = None


app = fastapi.FastAPI(
    docs_url = router.SWAGGER_PATH, 
    openapi_url = router.OPENAPI_JSON_PATH, 
    redoc_url = router.REDOC_PATH,
    lifespan = lifespan
)
app.include_router(router.router)

openapi = app.openapi()

components = openapi["components"]
schemas = components["schemas"]
schemas.pop("HTTPValidationError", None)
schemas.pop("ValidationError", None)
schemas = dict(
    sorted(
        schemas.items(), key = lambda item: item[1].get("title", item[0])
    )
)
openapi["components"]["schemas"] = schemas

for path in openapi["paths"].values():
    for method in ("get", "put", "post", "delete", "options", "head", "patch", "trace"):
        if method not in path:
            continue
        responses = path[method].get("responses", {})
        for status_code, response in list(responses.items()):
            if response.get("description") == "Validation Error":
                responses.pop(status_code)
