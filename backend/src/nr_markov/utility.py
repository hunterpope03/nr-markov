import typing

import pydantic


def title(name: str) -> typing.Callable:
    def decorator(cls: type[pydantic.BaseModel]) -> type[pydantic.BaseModel]:
        cls.model_config["title"] = name
        cls.model_rebuild(force = True)
        return cls

    return decorator
