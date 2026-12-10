import asyncio

import boto3

class S3Client: 
    def __init__(self, bucket: str) -> None:
        self.bucket = bucket

        self._boto3_client = boto3.client("s3")

    async def get_object(self, key: str) -> bytes: 
        response = await asyncio.to_thread(
            self._boto3_client.get_object, 
            Bucket = self.bucket, 
            Key = key
        )

        return await asyncio.to_thread(response["Body"].read)

    async def put_object(self, key: str, body: bytes, content_encoding: str, content_type: str) -> None: 
       await asyncio.to_thread(
            self._boto3_client.put_object, 
            Bucket = self.bucket, 
            Key = key, 
            Body = body, 
            ContentEncoding = content_encoding,
            ContentType = content_type
        )
