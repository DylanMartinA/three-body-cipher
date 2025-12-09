import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import get_args

from threebody.keystream import DEFAULT_KEYSTREAM, Extractor, KeystreamConfig
from threebody.seeding import DEFAULT_SEEDING, SEED_SIZE, SeedingConfig

RANGE_FIELDS = ('mass_range', 'position_range', 'velocity_range')


@dataclass(frozen=True)
class PublicParams:
    keystream: KeystreamConfig
    seeding: SeedingConfig


DEFAULT_PARAMS = PublicParams(keystream=DEFAULT_KEYSTREAM, seeding=DEFAULT_SEEDING)


def load_params(path: Path) -> PublicParams:
    sections = json.loads(path.read_text())
    keystream = KeystreamConfig(**sections['keystream'])
    # anything else would quietly fall through to the hashed extractor
    if keystream.extractor not in get_args(Extractor):
        raise ValueError(f'unknown extractor {keystream.extractor!r}')
    seeding_fields = dict(sections['seeding'])
    for name in RANGE_FIELDS:
        low, high = seeding_fields[name]
        seeding_fields[name] = (low, high)
    return PublicParams(keystream=keystream, seeding=SeedingConfig(**seeding_fields))


def load_seed(path: Path) -> bytes:
    # the error messages never quote the file, since it holds the secret
    message = f'seed file must hold {SEED_SIZE} bytes as hex'
    try:
        seed = bytes.fromhex(path.read_text().strip())
    except ValueError:
        # a utf-8 decoding error names the byte it stopped at
        raise ValueError(message) from None
    if len(seed) != SEED_SIZE:
        raise ValueError(message)
    return seed


def write_seed(path: Path, seed: bytes) -> None:
    # O_EXCL refuses an existing file, and the mode is set as the file is made, so there is no
    # moment when anyone else can read it
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w') as seed_file:
        seed_file.write(seed.hex() + '\n')
