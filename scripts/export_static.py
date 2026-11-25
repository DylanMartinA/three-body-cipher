import gzip
import hashlib
import json
import re
import shutil
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from threebody.api import body_values, keyed_orbit, rounded, starting_systems, validate
from threebody.api_models import KeyedDerivation, SampledPositions, SystemRequest
from threebody.config_files import DEFAULT_PARAMS
from threebody.keyed import DEFAULT_SPREAD
from threebody.public_key import keypair, sender_secret_key
from threebody.public_key_cipher import encrypt_to_public_key
from threebody.seeding import NONCE_SIZE
from threebody.simulation import Body

ROOT = Path(__file__).resolve().parent.parent
STATIC_DATA = ROOT / 'web' / 'public' / 'static-data'
# by their names in /api/systems; the two demo systems were picked for how they look in 3D. The
# page starts on the first, whose keyed orbit pulls visibly away from the public one at the default
# spread
SYSTEMS = ('demo seed 2, demo nonce 2', 'demo seed 5, demo nonce 3', 'figure eight', 'pythagorean')
SPREADS = (1e-6, 1e-3, 1e-1)
PUBLIC_KEY_SYSTEM = 'demo seed 2, demo nonce 2'
PUBLIC_KEY_MESSAGE = 'Encrypted to the demo public key ahead of time.'
# a hundred-thousandth of an orbit's size, far under a pixel; the api sends 7 digits
POSITION_DIGITS = 5
TIME_DIGITS = 7
# the bar shows two
SEPARATION_DIGITS = 3


def published(label: str) -> bytes:
    # every key and nonce here is published with the site, so it comes from a label anyone can hash
    return hashlib.sha256(f'static site {label}'.encode()).digest()


def published_nonce(label: str) -> bytes:
    return published(f'nonce {label}')[:NONCE_SIZE]


def file_id(name: str) -> str:
    return re.sub('[^a-z0-9]+', '-', name)


def compact(steps: SampledPositions) -> dict[str, Any]:
    return {
        'times': rounded(np.array(steps.times), TIME_DIGITS).tolist(),
        'positions': rounded(np.array(steps.positions), POSITION_DIGITS).tolist(),
    }


def keyed_file(derivation: KeyedDerivation) -> dict[str, Any]:
    # the public run and the sample times are the system's public file; the time it took is this
    # machine's, not the orbit's
    return {
        'keyed_steps': compact(derivation.keyed_steps),
        'separation': rounded(np.array(derivation.separation), SEPARATION_DIGITS).tolist(),
        'keystream': derivation.keystream,
        'extractor': derivation.extractor,
        'bytes_per_sample': derivation.bytes_per_sample,
        'rejections': derivation.rejections,
    }


def write(path: str, payload: dict[str, Any]) -> None:
    target = STATIC_DATA / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, separators=(',', ':')))


def export_system(
    name: str, system: list[Body], demo_key: bytes, wrong_key: bytes
) -> dict[str, Any]:
    folder = file_id(name)
    validation = validate(SystemRequest(system=body_values(system)))
    write(
        f'{folder}/public.json',
        {
            'sample_times': validation.sample_times,
            'steps': compact(validation.steps),
            'verdict': validation.verdict.model_dump(),
        },
    )
    keyed = []
    for spread in SPREADS:
        nonce = published_nonce(f'{name} {spread:.0e}')
        path = f'{folder}/keyed-{spread:.0e}.json'
        write(path, keyed_file(keyed_orbit(demo_key, nonce, system, spread)))
        keyed.append({'spread': spread, 'nonce': nonce.hex(), 'file': path})
    # the same system, spread and nonce as the default orbit, so a ciphertext made with the demo
    # key at the default spread opens to garbage with this one
    default = next(orbit for orbit in keyed if orbit['spread'] == DEFAULT_SPREAD)
    wrong_path = f'{folder}/wrong-key.json'
    write(
        wrong_path,
        keyed_file(keyed_orbit(wrong_key, bytes.fromhex(default['nonce']), system, DEFAULT_SPREAD)),
    )
    return {
        'id': folder,
        'name': name,
        'system': [asdict(body) for body in system],
        'public_file': f'{folder}/public.json',
        'keyed': keyed,
        'wrong_key': {**default, 'file': wrong_path},
    }


def export_public_key_example(system: list[Body]) -> dict[str, Any]:
    recipient = keypair(published('demo private key'))
    one_time = keypair(published('one-time private key'))
    nonce = published_nonce('public key example')
    ciphertext = encrypt_to_public_key(
        recipient.public,
        system,
        DEFAULT_SPREAD,
        PUBLIC_KEY_MESSAGE.encode(),
        DEFAULT_PARAMS,
        one_time=one_time,
        nonce=nonce,
    )
    secret = sender_secret_key(one_time, recipient.public)
    write('public-key.json', keyed_file(keyed_orbit(secret, nonce, system, DEFAULT_SPREAD)))
    return {
        'private_key': recipient.private.hex(),
        'public_key': recipient.public.hex(),
        'system_id': file_id(PUBLIC_KEY_SYSTEM),
        'spread': DEFAULT_SPREAD,
        'file': 'public-key.json',
        'ciphertext': ciphertext.hex(),
    }


def report() -> None:
    total = compressed = 0
    for path in sorted(STATIC_DATA.rglob('*.json')):
        contents = path.read_bytes()
        size, gzipped = len(contents), len(gzip.compress(contents))
        total += size
        compressed += gzipped
        name = path.relative_to(STATIC_DATA)
        print(f'{name!s:44} {size / 1e3:7.0f} KB {gzipped / 1e3:6.0f} KB gzipped')
    print(f'{"total":44} {total / 1e3:7.0f} KB {compressed / 1e3:6.0f} KB gzipped')


def main() -> None:
    # written from scratch, so a system dropped from the list leaves no file behind
    shutil.rmtree(STATIC_DATA, ignore_errors=True)
    demo_key, wrong_key = published('demo key'), published('wrong key')
    named = {
        start.name: [Body(**body.model_dump()) for body in start.system]
        for start in starting_systems()
    }
    write(
        'index.json',
        {
            'demo_key': demo_key.hex(),
            'wrong_key': wrong_key.hex(),
            'spreads': list(SPREADS),
            'systems': [export_system(name, named[name], demo_key, wrong_key) for name in SYSTEMS],
            'public_key': export_public_key_example(named[PUBLIC_KEY_SYSTEM]),
        },
    )
    report()


if __name__ == '__main__':
    main()
