import asyncio
import sys

from .interfaces import cli


if __name__ == "__main__":
    command = sys.argv[1:]
    function = cli.handle_command(command)
    asyncio.run(function)
