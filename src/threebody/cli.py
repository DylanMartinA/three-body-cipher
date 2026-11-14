import argparse
import os
import secrets
import signal
import sys
import threading
import time
from pathlib import Path

import uvicorn

from threebody.api import app
from threebody.cipher import decrypt, encrypt, new_nonce
from threebody.config_files import DEFAULT_PARAMS, load_params, load_seed, write_seed
from threebody.seeding import SEED_SIZE

# the api takes seeds, so it only ever listens on this machine, with no option to change it
HOST = '127.0.0.1'
DEFAULT_PORT = 8000
SHUTDOWN_SIGNALS = {signal.SIGINT, signal.SIGTERM}
# nothing interrupts a rebound integration, and a request can run them for minutes, so a stop
# waits this long for requests still running and then leaves them
SHUTDOWN_GRACE = 2.0


def stop_on_signal(server: uvicorn.Server) -> None:
    signal.sigwait(SHUTDOWN_SIGNALS)
    server.should_exit = True
    time.sleep(SHUTDOWN_GRACE)
    # still here, so a worker thread in the middle of a request is holding the process open
    print(
        f'threebody: stopped with a request still running after {SHUTDOWN_GRACE:g} s',
        file=sys.stderr,
        flush=True,
    )
    os._exit(1)


def run_until_signal(server: uvicorn.Server) -> None:
    # rebound swaps in its own sigint handler whenever it integrates and never puts uvicorn's
    # back, so ctrl+c would only end the integration running, if any; instead every thread
    # blocks both signals and one waits for them
    signal.pthread_sigmask(signal.SIG_BLOCK, SHUTDOWN_SIGNALS)
    threading.Thread(target=stop_on_signal, args=(server,), daemon=True).start()
    server.run()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog='threebody',
        description='Experimental XOR stream cipher keyed by a three-body simulation. Not secure.',
    )
    commands = parser.add_subparsers(dest='command', required=True)
    keygen = commands.add_parser(
        'keygen', help='write a new random seed to a file only you can read'
    )
    keygen.add_argument('seed_file', type=Path)
    for name in ('encrypt', 'decrypt'):
        command = commands.add_parser(name, help=f'{name} a file')
        command.add_argument('--seed-file', type=Path, required=True, help='hex seed file')
        command.add_argument(
            '--params', type=Path, help='public params json, the built-in defaults if left out'
        )
        command.add_argument('input', type=Path)
        command.add_argument('output', type=Path)
    serve = commands.add_parser('serve', help=f'run the local api on {HOST}')
    serve.add_argument('--port', type=int, default=DEFAULT_PORT)
    args = parser.parse_args(argv)
    if args.command == 'serve':
        url = f'http://{HOST}:{args.port}'
        print(f'threebody api at {url}/api, docs at {url}/docs', flush=True)
        run_until_signal(uvicorn.Server(uvicorn.Config(app, host=HOST, port=args.port)))
        return
    try:
        if args.command == 'keygen':
            # the one place a seed is made, and it goes straight to the file
            write_seed(args.seed_file, secrets.token_bytes(SEED_SIZE))
            return
        params = load_params(args.params) if args.params else DEFAULT_PARAMS
        seed = load_seed(args.seed_file)
        message = args.input.read_bytes()
        if args.command == 'encrypt':
            result = encrypt(seed, new_nonce(), message, params)
        else:
            result = decrypt(seed, message, params)
        args.output.write_bytes(result)
    except (OSError, ValueError) as error:
        sys.exit(f'threebody: error: {error}')
