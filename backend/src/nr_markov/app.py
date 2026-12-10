import os

import pydantic


class Settings(pydantic.BaseModel):
    api_host: str
    api_port: int
    api_debug: bool
    dynamodb_table: str
    s3_bucket: str
    username: str
    password: str


def load_settings() -> Settings:
    settings = Settings.model_construct()

    settings.api_host = os.environ["NR_MARKOV_API_HOST"]
    settings.api_port = int(os.environ["NR_MARKOV_API_PORT"])
    settings.api_debug = bool(os.environ["NR_MARKOV_API_DEBUG"])
    settings.dynamodb_table = os.environ["NR_MARKOV_DYNAMODB_TABLE"]
    settings.s3_bucket = os.environ["NR_MARKOV_S3_BUCKET"]
    settings.username = os.environ["NR_MARKOV_USERNAME"]
    settings.password = os.environ["NR_MARKOV_PASSWORD"]

    return Settings.model_validate(settings)
