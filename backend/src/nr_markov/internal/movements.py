import asyncio
import datetime
import json
import logging
import time
import typing
import uuid

import stomp
import stomp.exception
import stomp.utils

import pydantic

from nr_markov.integrations.dynamo_db import DynamoDBClient
from nr_markov.integrations.network_rail import NetworkRailRealTimeClient
from nr_markov.utility import title


logger = logging.getLogger(__name__)
MOVEMENTS_PER_SECOND = 25


@title("Movement")
class Movement(pydantic.BaseModel):
    train_id: str = pydantic.Field(min_length = 1)
    timestamp_ms: int = pydantic.Field(ge = 0, lt = 10**20)
    location_stanox: str
    event_type: str
    
    planned_timestamp_ms: int
    next_location_stanox: str | None = None
    platform: str | None = None
    direction: str | None = None
    line: str | None = None
    route: str | None = None
    
    toc_id: str | None = None
    train_service_code: str | None = None
    division_code: str | None = None
    
    variation_minutes: int | None = None
    variation_status: str | None = None
    train_terminated: bool = False
    delay_monitoring_point: bool = False
    
    received_at: pydantic.AwareDatetime
    feed: str = "TRAIN_MVT_ALL_TOC"


async def create_movement(dynamodb_client: DynamoDBClient, event: Movement) -> str:
    movement_id = str(uuid.uuid4())
    item = {
        "movement_id": movement_id,
        "movement": event.model_dump_json(),
    }
    await dynamodb_client.put_item(item)
    return movement_id


async def read_movement(dynamodb_client: DynamoDBClient, movement_id: str) -> dict[str, Movement] | None:
    key = {"movement_id": movement_id}
    item = await dynamodb_client.get_item(key)
    if item is None:
        return None

    return {movement_id: Movement.model_validate_json(item["movement"])}


async def read_movements(dynamodb_client: DynamoDBClient, start_key: dict[str, str] | None = None) -> tuple[dict[str, Movement], dict[str, str] | None]:
    items, next_key = await dynamodb_client.scan_items(start_key)

    movements = {
        i["movement_id"]: Movement.model_validate_json(i["movement"])
        for i in items
    }

    return movements, next_key


class MovementListener(stomp.ConnectionListener):
    def __init__(self, dynamodb_client: DynamoDBClient) -> None:
        self.dynamodb_client = dynamodb_client
        self.feed = "TRAIN_MVT_ALL_TOC"
        self._loop: asyncio.AbstractEventLoop | None = None
        self.connection_event = asyncio.Event()
        self.connection_failed = False
        self._movement_timestamps: list[float] = []

    def set_event_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def on_connected(self, _frame: stomp.utils.Frame) -> None:
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self.connection_event.set)

    def on_error(self, frame: stomp.utils.Frame) -> None:
        logger.error(f"stomp error: {frame.body}")
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._connection_failed)

    def on_disconnected(self) -> None:
        logger.warning("stomp disconnected")
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._connection_failed)

    def _connection_failed(self) -> None:
        self.connection_failed = True
        self.connection_event.set()

    def on_message(self, frame: stomp.utils.Frame) -> None:
        logger.info("received message from stomp")
        try:
            messages = json.loads(frame.body) # type: ignore
            if not isinstance(messages, list):
                messages = [messages]
            logger.info(f"parsing {len(messages)} movement(s)")
            for index, msg in enumerate(messages):
                now = time.monotonic()
                self._movement_timestamps = [
                    timestamp for timestamp in self._movement_timestamps
                    if now - timestamp < 1
                ]
                if len(self._movement_timestamps) >= MOVEMENTS_PER_SECOND:
                    logger.warning(f"dropping {len(messages) - index} movement(s): rate limit reached")
                    break

                self._movement_timestamps.append(now)
                self._process_message(msg)
        except Exception as e:
            logger.error(f"failed to process message: {e}")

    def _process_message(self, msg: dict) -> None:
        try:
            body = msg.get("body", {})
            train_id = body.get("train_id")
            timestamp_ms = body.get("actual_timestamp")
            if not train_id or timestamp_ms is None:
                logger.debug("skipping message: missing train_id or timestamp")
                return
            
            timestamp_int = int(timestamp_ms)
            planned_timestamp_ms = int(body.get("planned_timestamp", timestamp_int))
            
            event = Movement(
                train_id = train_id,
                timestamp_ms = timestamp_int,
                location_stanox = body.get("loc_stanox", ""),
                event_type = body.get("event_type", "UNKNOWN"),
                planned_timestamp_ms = planned_timestamp_ms,
                next_location_stanox = body.get("next_report_stanox"),
                platform = body.get("platform"),
                direction = body.get("direction_ind"),
                line = body.get("line_ind"),
                route = body.get("route"),
                toc_id = body.get("toc_id"),
                train_service_code = body.get("train_service_code"),
                division_code = body.get("division_code"),
                variation_minutes = int(body["timetable_variation"]) if body.get("timetable_variation") else None,
                variation_status = body.get("variation_status"),
                train_terminated = body.get("train_terminated", "false").lower() == "true",
                delay_monitoring_point = body.get("delay_monitoring_point", "false").lower() == "true",
                received_at = datetime.datetime.now(datetime.UTC),
                feed = self.feed,
            )
            
            if self._loop:
                future = asyncio.run_coroutine_threadsafe(create_movement(self.dynamodb_client, event), self._loop)
                movement_id = future.result(timeout = 5)
            else:
                movement_id = asyncio.run(create_movement(self.dynamodb_client, event))
            logger.info(f"stored movement: {movement_id}")
        except Exception as e:
            logger.error(f"failed to store movement: {e}")


async def _run_stomp_call(call: typing.Callable[[], None]) -> None:
    task = asyncio.create_task(asyncio.to_thread(call))
    try:
        await asyncio.shield(task)
    except asyncio.CancelledError:
        try:
            await task
        except (stomp.exception.StompException, OSError):
            logger.exception("stomp call failed during shutdown")
        raise


async def listen_for_movements(
    network_rail_client: NetworkRailRealTimeClient,
    dynamodb_client: DynamoDBClient,
) -> None:
    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    formatter = logging.Formatter('[%(asctime)s] %(name)s - %(levelname)s - %(message)s')
    console.setFormatter(formatter)
    logger.addHandler(console)
    logger.setLevel(logging.INFO)
    
    try:
        logger.info("starting movement listener")
        while True:
            connection = network_rail_client.stomp_connection
            listener = MovementListener(dynamodb_client)
            listener.set_event_loop(asyncio.get_running_loop())
            connection.set_listener("movement-listener", listener)

            try:
                logger.info("connecting to stomp")
                await _run_stomp_call(
                    lambda: connection.connect(network_rail_client.username, network_rail_client.password, False)
                )
                await asyncio.wait_for(listener.connection_event.wait(), timeout = 20)
                listener.connection_event.clear()

                if listener.connection_failed or not connection.is_connected():
                    logger.warning("stomp connection failed")
                else:
                    logger.info("subscribing to train_mvt_all_toc feed")
                    await _run_stomp_call(
                        lambda: connection.subscribe(f"/topic/{listener.feed}", "nr-markov-movements")
                    )
                    logger.info("subscribed. listening for movements")

                    while not listener.connection_failed and connection.is_connected():
                        try:
                            await asyncio.wait_for(listener.connection_event.wait(), timeout = 1)
                            listener.connection_event.clear()
                        except TimeoutError:
                            pass

            except (stomp.exception.StompException, OSError, TimeoutError):
                logger.exception("stomp connection or subscription failed")
            finally:
                connection.remove_listener("movement-listener")
                connection.transport.disconnect_socket()

            logger.info("retrying stomp connection in 5 seconds")
            await asyncio.sleep(5)
            network_rail_client.reset_connection()
            
    finally:
        logger.info("listener shut down")
        logger.removeHandler(console)
        console.close()
