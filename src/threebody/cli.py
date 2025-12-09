import argparse
import sys
from pathlib import Path

from threebody.cipher import decrypt, encrypt, new_nonce
from threebody.config_files import DEFAULT_PARAMS, load_params, load_seed


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog='threebody',
        description='Experimental XOR stream cipher keyed by a three-body simulation. Not secure.',
    )
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('encrypt', 'decrypt'):
        command = commands.add_parser(name, help=f'{name} a file')
        command.add_argument('--seed-file', type=Path, required=True, help='hex seed file')
        command.add_argument(
            '--params', type=Path, help='public params json, the built-in defaults if left out'
        )
        command.add_argument('input', type=Path)
        command.add_argument('output', type=Path)
    args = parser.parse_args(argv)
    try:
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
