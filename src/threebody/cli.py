import argparse
import secrets
import sys
from pathlib import Path

import uvicorn

from threebody.api import app
from threebody.cipher import decrypt, encrypt, new_nonce
from threebody.config_files import DEFAULT_PARAMS, load_params, load_seed, write_seed
from threebody.seeding import SEED_SIZE

# the api takes seeds, so it only ever listens on this machine, with no option to change it
HOST = '127.0.0.1'
DEFAULT_PORT = 8000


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
        uvicorn.run(app, host=HOST, port=args.port)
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
