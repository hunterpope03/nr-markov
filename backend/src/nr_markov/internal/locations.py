import gzip
import json

import pydantic

from nr_markov.integrations.network_rail import NetworkRailStaticClient
from nr_markov.integrations.s3 import S3Client
from nr_markov.utility import title


LOCATIONS_S3_KEY = "locations/locations.json"
LOCATIONS_S3_CONTENT_ENCODING = "gzip"
LOCATIONS_S3_CONTENT_TYPE = "application/json"


@title("Location.Site")
class Site(pydantic.BaseModel):
    name: str | None
    ticketing_id: int
    passenger_id: str | None = None
    international_id: str | None = None
    timetable_id: str | None = None


@title("Location")
class Location(pydantic.BaseModel):
    sites: list[Site]


async def _get_locations(network_rail_static_client: NetworkRailStaticClient) -> dict[str, Location]:
    corpus = await network_rail_static_client.get_corpus()

    locations: dict[str, Location] = {}

    for e in corpus.TIPLOCDATA: 
        location_id = e.STANOX

        if not location_id: 
            continue

        site = Site(
            name = e.NLCDESC,
            ticketing_id = e.NLC, 
            international_id = e.UIC,  
            passenger_id = e.ALPHA,
            timetable_id = e.TIPLOC,
        )

        if location_id in locations: 
            locations[location_id].sites.append(site)
        else: 
            sites = [site]
            locations[location_id] = Location(sites = sites)

    return locations


async def read_locations(s3_client: S3Client) -> dict[str, Location]:
    locations_bytes = await s3_client.get_object(LOCATIONS_S3_KEY)
    locations_json = gzip.decompress(locations_bytes).decode()
    locations_dict = json.loads(locations_json)

    return {
        id: Location.model_validate(l)
        for id, l in locations_dict.items()
    }


async def update_locations(
    network_rail_static_client: NetworkRailStaticClient,
    s3_client: S3Client,
) -> None:
    locations = await _get_locations(network_rail_static_client)
    
    locations_dict = {
        id: l.model_dump(mode = "json")
        for id, l in locations.items()
    }
    locations_json = json.dumps(locations_dict, indent = 4)
    locations_bytes = gzip.compress(locations_json.encode())

    await s3_client.put_object(
        LOCATIONS_S3_KEY,
        locations_bytes,
        LOCATIONS_S3_CONTENT_ENCODING,
        LOCATIONS_S3_CONTENT_TYPE,
    )
