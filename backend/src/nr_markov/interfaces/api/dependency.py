import fastapi

from nr_markov.integrations.dynamo_db import DynamoDBClient
from nr_markov.integrations.network_rail import NetworkRailStaticClient
from nr_markov.integrations.s3 import S3Client


def _network_rail_static_client(request: fastapi.Request) -> NetworkRailStaticClient: 
    return request.app.state.network_rail_static_client


def _s3_client(request: fastapi.Request) -> S3Client: 
    return request.app.state.s3_client


def _dynamo_db_client(request: fastapi.Request) -> DynamoDBClient:
    return request.app.state.dynamo_db_client


on_dynamo_db_client: DynamoDBClient = fastapi.Depends(_dynamo_db_client)
on_network_rail_static_client: NetworkRailStaticClient = fastapi.Depends(_network_rail_static_client)
on_s3_client: S3Client = fastapi.Depends(_s3_client)
