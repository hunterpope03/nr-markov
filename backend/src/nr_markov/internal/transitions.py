import collections
import collections.abc
import itertools
import logging

import pydantic

from nr_markov.integrations.dynamo_db import DynamoDBClient
from nr_markov.internal.movements import Movement, read_movements
from nr_markov.utility import title


logger = logging.getLogger(__name__)
TRANSITION_SCAN_PAGE_LIMIT = 5


@title("TransitionPrediction")
class TransitionPrediction(pydantic.BaseModel):
    next_location_id: str
    probability: float


def calculate_transitions(movements: collections.abc.Iterable[Movement]) -> dict[str, dict[str, float]]:
    trains: dict[str, list[Movement]] = {}
    for movement in movements:
        trains.setdefault(movement.train_id, []).append(movement)

    counts: dict[str, collections.Counter[str]] = {}
    for train in trains.values():
        train.sort(key = lambda movement: movement.timestamp_ms)
        previous = None

        for _, group in itertools.groupby(train, key = lambda movement: movement.timestamp_ms):
            reports = list(group)
            locations = {movement.location_stanox.strip() for movement in reports}

            if "" in locations:
                logger.warning("skipping movement reports with a missing location")
                previous = None
            elif len(locations) != 1:
                previous = None
            else:
                location = locations.pop()
                if previous is not None and location != previous:
                    counts.setdefault(previous, collections.Counter())[location] += 1
                previous = location

            if any(movement.train_terminated for movement in reports):
                previous = None

    transitions: dict[str, dict[str, float]] = {}
    for origin, destinations in counts.items():
        total = sum(destinations.values())
        transitions[origin] = {
            destination: count / total
            for destination, count in destinations.items()
        }

    return transitions


async def read_transitions(dynamodb_client: DynamoDBClient) -> dict[str, dict[str, float]]:
    movements: dict[str, Movement] = {}
    start_key = None

    for _ in range(TRANSITION_SCAN_PAGE_LIMIT):
        page, start_key = await read_movements(dynamodb_client, start_key)
        movements.update(page)
        if start_key is None:
            break

    return calculate_transitions(movements.values())
