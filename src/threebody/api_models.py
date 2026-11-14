from pydantic import BaseModel, ConfigDict, Field

from threebody.chaos import BodyField
from threebody.keyed import DEFAULT_SPREAD
from threebody.keystream import Extractor
from threebody.seeding import Rejection


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)


class SeedKey(Strict):
    demo_seed: str | None = None
    seed: str | None = None


class Key(SeedKey):
    demo_nonce: str | None = None
    nonce: str | None = None


class DeriveRequest(Strict):
    key: Key


class EncryptRequest(Strict):
    key: Key
    message: str


class DecryptRequest(Strict):
    # the nonce is the start of the ciphertext, so only the seed is needed
    key: SeedKey
    ciphertext: str


class DemoNonce(BaseModel):
    name: str
    nonce: str


class DemoKeys(BaseModel):
    seeds: list[str]
    nonces: list[DemoNonce]


class BodyValues(Strict):
    mass: float = Field(gt=0.0)
    x: float
    y: float
    z: float
    vx: float
    vy: float
    vz: float


class RunRequest(Strict):
    preset: str | None = None
    bodies: list[BodyValues] | None = Field(default=None, min_length=3, max_length=3)
    nudge: float = 1e-8


class SystemRequest(Strict):
    system: list[BodyValues] = Field(min_length=3, max_length=3)


class KeyedRequest(SystemRequest):
    # 32 bytes as hex
    secret: str
    spread: float = DEFAULT_SPREAD


class KeyedDeriveRequest(KeyedRequest):
    # 16 bytes as hex
    nonce: str


class KeyedEncryptRequest(KeyedRequest):
    # to match a keyed orbit already derived; left out, a fresh one is drawn
    nonce: str | None = None
    message: str


class KeyedDecryptRequest(Strict):
    # the nonce, spread and public system are in the ciphertext's header
    secret: str
    ciphertext: str


class PublicKeyEncryptRequest(SystemRequest):
    # the recipient's, 32 bytes as hex
    public_key: str
    spread: float = DEFAULT_SPREAD
    message: str


class PublicKeyDecryptRequest(Strict):
    # the one-time public key, nonce, spread and public system are in the ciphertext's header
    private_key: str
    ciphertext: str


class SampledPositions(BaseModel):
    times: list[float]
    # one flat list per body: x, y and z at each sample in turn
    positions: list[list[float]]


class Derivation(BaseModel):
    bodies: list[BodyValues]
    # the keystream's samples, which every ias15 step of the same run from the first one on
    # passes through, to draw
    sample_times: list[float]
    steps: SampledPositions
    keystream: str
    extractor: Extractor
    # sample i made keystream bytes i * bytes_per_sample up to the next sample's
    bytes_per_sample: int
    rejections: list[Rejection]
    derive_seconds: float


class Nudge(BaseModel):
    # counted from 0, so body_index 0 is the first body
    body_index: int
    field: BodyField
    amount: float


class TwinRun(BaseModel):
    bodies: list[BodyValues]
    nudge: Nudge
    original: SampledPositions
    nudged: SampledPositions
    # phase space distance between the two at each sample
    separation: list[float]


class StartingSystem(BaseModel):
    name: str
    system: list[BodyValues]


class Verdict(BaseModel):
    # null when the system passes every check a keyed orbit has to
    reason: Rejection | None
    # counted from 0, where the checks can tell which body and when
    body_index: int | None
    time: float | None


class Validation(BaseModel):
    # the recentered system on the keystream's schedule, as keyed derivation runs it, up to any
    # stall
    sample_times: list[float]
    steps: SampledPositions
    verdict: Verdict


class KeyedDerivation(BaseModel):
    # both on the keystream's schedule, the public one recentered as keyed derivation runs it
    sample_times: list[float]
    public_steps: SampledPositions
    keyed_steps: SampledPositions
    # phase space distance between the two at each sample
    separation: list[float]
    keystream: str
    extractor: Extractor
    # sample i made keystream bytes i * bytes_per_sample up to the next sample's
    bytes_per_sample: int
    rejections: list[Rejection]
    derive_seconds: float


class Sealed(BaseModel):
    # hex of the nonce, or the keyed or public key format's whole header, then the message xored
    # with the keystream
    ciphertext: str


class PublicKeySealed(Sealed):
    # from the secret key the one-time key makes, which never leaves the server
    orbit: KeyedDerivation


class Opened(BaseModel):
    plaintext: str
    # true when the bytes aren't utf-8, as a wrong seed almost always gives, and plaintext is
    # their hex
    hex: bool


class KeyedOpened(Opened):
    # from the ciphertext's header, so the app can show the orbits it came from
    system: list[BodyValues]
    spread: float
    nonce: str


class PublicKeyOpened(KeyedOpened):
    # from the secret key the private key makes, which never leaves the server
    orbit: KeyedDerivation
