import copy

import uvicorn
import uvicorn.config


def start(host: str, port: int, debug: bool) -> None:
    log_config = copy.deepcopy(uvicorn.config.LOGGING_CONFIG)
    log_config["formatters"]["default"]["fmt"] = '[%(asctime)s] %(name)s - %(levelname)s - %(message)s'
    log_config["formatters"]["access"]["fmt"] = '[%(asctime)s] %(name)s - %(levelname)s - %(message)s'
    log_config["handlers"]["access"]["stream"] = "ext://sys.stderr"

    uvicorn.run(
        "nr_markov.interfaces.api.app:app",
        host = host,
        port = port,
        reload = debug,
        log_config = log_config
    )
