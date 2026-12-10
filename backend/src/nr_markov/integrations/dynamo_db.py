import asyncio
import logging

import boto3
from botocore.exceptions import ClientError


logger = logging.getLogger(__name__)

SCAN_MAX_ATTEMPTS = 5
SCAN_RETRY_BASE_SECONDS = 0.5
SCAN_RETRY_MAX_SECONDS = 8
SCAN_THROTTLE_CODES = {
    "ProvisionedThroughputExceededException",
    "RequestLimitExceeded",
    "Throttling",
    "ThrottlingException",
}


class DynamoDBClient:
    def __init__(self, table: str) -> None:
        self.table = table
        self._table = boto3.resource("dynamodb").Table(self.table) # type: ignore

    async def get_item(self, key: dict[str, str]) -> dict[str, str] | None:
        response = await asyncio.to_thread(self._table.get_item, Key = key)
        return response.get("Item")

    async def put_item(self, item: dict[str, str]) -> None:
        await asyncio.to_thread(self._table.put_item, Item = item)

    async def scan_items(self, start_key: dict[str, str] | None = None) -> tuple[list[dict[str, str]], dict[str, str] | None]:
        scan_args = {} if start_key is None else {"ExclusiveStartKey": start_key}
        for attempt in range(SCAN_MAX_ATTEMPTS):
            try:
                response = await asyncio.to_thread(self._table.scan, **scan_args)
                break
            except ClientError as error:
                error_code = error.response.get("Error", {}).get("Code")
                if error_code not in SCAN_THROTTLE_CODES:
                    raise
                if attempt + 1 == SCAN_MAX_ATTEMPTS:
                    logger.error(f"DynamoDB scan remained throttled after {SCAN_MAX_ATTEMPTS} attempts")
                    raise

                delay = min(SCAN_RETRY_BASE_SECONDS * 2**attempt, SCAN_RETRY_MAX_SECONDS)
                logger.warning(f"DynamoDB scan throttled; retrying in {delay} seconds")
                await asyncio.sleep(delay)

        return response["Items"], response.get("LastEvaluatedKey") or None
