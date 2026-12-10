import gzip
import json

import pydantic

from nr_markov.integrations.network_rail import NetworkRailStaticClient
from nr_markov.integrations.s3 import S3Client
from nr_markov.utility import title


BERTH_STEPS_S3_KEY = "berth-steps/berth-steps.json"
BERTH_STEPS_S3_CONTENT_ENCODING = "gzip"
BERTH_STEPS_S3_CONTENT_TYPE = "application/json"


@title("BerthStep.ReportingPoint")
class ReportingPoint(pydantic.BaseModel):
    step_type: str
    from_berth: str | None
    to_berth: str | None
    location_id: str
    event: str | None
    platform: str | None = None
    to_line: str | None
    berth_offset: str
    route: str | None
    from_line: str | None
    train_describer: str | None
    comment: str
    station_name: str | None


@title("BerthStep")
class BerthStep(pydantic.BaseModel):
    reporting_points: list[ReportingPoint]


async def _get_berth_steps(network_rail_static_client: NetworkRailStaticClient) -> dict[str, BerthStep]:
    smart = await network_rail_static_client.get_smart()
    berth_steps: dict[str, BerthStep] = {}

    for entry in smart.BERTHDATA:
        td = entry.TD
        from_berth = entry.FROMBERTH
        to_berth = entry.TOBERTH

        if not (td and from_berth and to_berth):
            continue

        id = f"{td}-{from_berth}-{to_berth}"
        reporting_point = ReportingPoint(
            step_type = entry.STEPTYPE,
            from_berth = entry.FROMBERTH,
            to_berth = entry.TOBERTH,
            location_id = entry.STANOX,
            event = entry.EVENT,
            platform = entry.PLATFORM,
            to_line = entry.TOLINE,
            berth_offset = entry.BERTHOFFSET,
            route = entry.ROUTE,
            from_line = entry.FROMLINE,
            train_describer = entry.TD,
            comment = entry.COMMENT,
            station_name = entry.STANME,
        )

        if id in berth_steps:
            berth_steps[id].reporting_points.append(reporting_point)
        else:
            berth_steps[id] = BerthStep(reporting_points = [reporting_point])

    return berth_steps


async def read_berth_steps(s3_client: S3Client) -> dict[str, BerthStep]:
    berth_step_bytes = await s3_client.get_object(BERTH_STEPS_S3_KEY)
    berth_steps_json = gzip.decompress(berth_step_bytes).decode()
    berth_steps_dict = json.loads(berth_steps_json)

    return {
        id: BerthStep.model_validate(l)
        for id, l in berth_steps_dict.items()
    }


async def update_berth_steps(
    network_rail_static_client: NetworkRailStaticClient,
    s3_client: S3Client
) -> None:
    berth_steps = await _get_berth_steps(network_rail_static_client)
    berth_steps_dict = {
        id: l.model_dump(mode = "json")
        for id, l in berth_steps.items()
    }
    berth_steps_json = json.dumps(berth_steps_dict, indent = 4)
    berth_steps_bytes = gzip.compress(berth_steps_json.encode())

    await s3_client.put_object(
        BERTH_STEPS_S3_KEY,
        berth_steps_bytes,
        BERTH_STEPS_S3_CONTENT_ENCODING,
        BERTH_STEPS_S3_CONTENT_TYPE,
    )
