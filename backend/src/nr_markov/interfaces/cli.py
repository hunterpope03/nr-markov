import asyncio
import multiprocessing
import signal
import sys

from nr_markov.app import load_settings
from nr_markov.integrations.network_rail import NetworkRailRealTimeClient
from nr_markov.integrations.dynamo_db import DynamoDBClient
from nr_markov.interfaces.api import server
from nr_markov.internal.movements import listen_for_movements


async def handle_command(command: list[str]) -> None:
    if not command:
        print("no command")
        sys.exit(1)

    match command:
        case ["start"]:
            from nr_markov.interfaces.api import app

            api = multiprocessing.get_context("spawn").Process(
                target = server.start,
                args = (app.settings.api_host, app.settings.api_port, app.settings.api_debug),
            )
            stop = asyncio.Event()
            loop = asyncio.get_running_loop()
            loop.add_signal_handler(signal.SIGTERM, stop.set)
            listener = None

            try:
                api.start()
                listener = asyncio.create_task(handle_command(["listen"]))

                while api.is_alive() and not listener.done() and not stop.is_set():
                    await asyncio.sleep(1)

                if stop.is_set():
                    return

                if listener.done():
                    await listener
                    raise RuntimeError("movement listener stopped")

                raise RuntimeError(f"api stopped with exit code {api.exitcode}")
            finally:
                try:
                    if listener is not None and not listener.done():
                        listener.cancel()
                        try:
                            await listener
                        except asyncio.CancelledError:
                            pass
                finally:
                    try:
                        if api.pid is not None:
                            if api.is_alive():
                                api.terminate()
                            await asyncio.to_thread(api.join, 10)
                            if api.is_alive():
                                api.kill()
                                await asyncio.to_thread(api.join)
                    finally:
                        loop.remove_signal_handler(signal.SIGTERM)

        case ["api"]:
            from nr_markov.interfaces.api import app
            server.start(app.settings.api_host, app.settings.api_port, app.settings.api_debug)

        case ["listen"]:
            settings = load_settings()

            nr_client = NetworkRailRealTimeClient(settings.username, settings.password)
            dynamo_db_client = DynamoDBClient(settings.dynamodb_table)
            await listen_for_movements(nr_client, dynamo_db_client)

        case _: 
            print(f"invalid command: {"".join(command)}")
            sys.exit(1)
