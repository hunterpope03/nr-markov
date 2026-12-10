import json

import fastapi

from nr_markov.internal.berth_steps import BerthStep, read_berth_steps, update_berth_steps
from nr_markov.internal.locations import Location, read_locations, update_locations
from nr_markov.internal.movements import Movement, read_movement, read_movements
from nr_markov.internal.transitions import TransitionPrediction, read_transitions
from nr_markov.integrations.dynamo_db import DynamoDBClient
from nr_markov.integrations.network_rail import NetworkRailStaticClient
from nr_markov.integrations.s3 import S3Client

from .dependency import on_dynamo_db_client, on_network_rail_static_client, on_s3_client


SWAGGER_PATH = f"/swagger"
OPENAPI_JSON_PATH = f"/openapi.json"
REDOC_PATH = f"/redocly"


router = fastapi.APIRouter()


@router.get("/", include_in_schema = False)
@router.get("/docs", include_in_schema = False)
async def _() -> fastapi.Response:
    return fastapi.responses.RedirectResponse(SWAGGER_PATH)


@router.get(f"/locations", response_model = dict[str, Location], summary = " ")
async def get_locations(s3_client: S3Client = on_s3_client) -> fastapi.Response:
    locations = await read_locations(s3_client)
    locations_dict = {
        id: l.model_dump(mode = "json")
        for id, l in locations.items()
    }
    locations_json = json.dumps(locations_dict, indent = 4)

    status_code = 200
    media_type = "application/json"

    return fastapi.Response(locations_json, status_code, media_type = media_type)


@router.put(f"/locations", response_model = dict[str, Location], summary = " ")
async def put_locations(
    network_rail_static_client: NetworkRailStaticClient = on_network_rail_static_client, 
    s3_client: S3Client = on_s3_client
) -> fastapi.Response:
    await update_locations(network_rail_static_client, s3_client)
    return await get_locations(s3_client)


@router.get(f"/berth-steps", response_model = dict[str, BerthStep], summary = " ")
async def get_berth_steps(s3_client: S3Client = on_s3_client) -> fastapi.Response:
    berth_steps = await read_berth_steps(s3_client)
    berth_steps_dict = {
        id: l.model_dump(mode = "json")
        for id, l in berth_steps.items()
    }
    berth_steps_json = json.dumps(berth_steps_dict, indent = 4)

    status_code = 200
    media_type = "application/json"

    return fastapi.Response(berth_steps_json, status_code, media_type = media_type)


@router.put(f"/berth-steps", response_model = dict[str, BerthStep], summary = " ")
async def put_berth_steps(
    network_rail_static_client: NetworkRailStaticClient = on_network_rail_static_client,
    s3_client: S3Client = on_s3_client,
) -> fastapi.Response:
    await update_berth_steps(network_rail_static_client, s3_client)
    return await get_berth_steps(s3_client)


@router.get(
    "/movements",
    response_model = dict[str, Movement],
    responses = {
        200: {
            "headers": {
                "X-Next-Movement-Id": {
                    "description": "Pass this value as start_after to read the next page.",
                    "schema": {"type": "string"},
                },
            },
        },
    },
)
async def get_movements(
    response: fastapi.Response,
    dynamo_db_client: DynamoDBClient = on_dynamo_db_client,
    start_after: str | None = fastapi.Query(default = None, min_length = 1),
) -> dict[str, Movement]:
    start_key = {"movement_id": start_after} if start_after is not None else None

    movements, next_key = await read_movements(dynamo_db_client, start_key)
    if next_key is not None:
        response.headers["X-Next-Movement-Id"] = next_key["movement_id"]

    return movements


@router.get("/movements/{movement_id}", response_model = dict[str, Movement])
async def get_movement(
    movement_id: str,
    dynamo_db_client: DynamoDBClient = on_dynamo_db_client,
) -> dict[str, Movement]:
    movement = await read_movement(dynamo_db_client, movement_id)

    if movement is None:
        raise fastapi.HTTPException(status_code = 404, detail = f"movement not found with id '{movement_id}'")
    
    return movement


@router.get("/transitions", response_model = dict[str, dict[str, float]])
async def get_transitions(
    dynamo_db_client: DynamoDBClient = on_dynamo_db_client,
) -> dict[str, dict[str, float]]:
    return await read_transitions(dynamo_db_client)


@router.get("/transitions/{location_id}/prediction", response_model = TransitionPrediction)
async def get_transition_prediction(
    location_id: str,
    dynamo_db_client: DynamoDBClient = on_dynamo_db_client,
) -> TransitionPrediction:
    transitions = await read_transitions(dynamo_db_client)
    if location_id not in transitions:
        raise fastapi.HTTPException(status_code = 404, detail = f"no transitions found for location '{location_id}'")

    next_location_id, probability = min(transitions[location_id].items(), key = lambda item: (-item[1], item[0]))
    return TransitionPrediction(next_location_id = next_location_id, probability = probability)
