// the shapes in src/threebody/api.py

export type BodyValues = {
  mass: number
  x: number
  y: number
  z: number
  vx: number
  vy: number
  vz: number
}

export type SampledPositions = {
  times: number[]
  // one flat list per body: x, y and z at each time in turn
  positions: number[][]
}

export type Rejection = 'unbound' | 'stall' | 'drift' | 'escape' | 'leaving'

export type StartingSystem = { name: string; system: BodyValues[] }

export type SystemRequest = { system: BodyValues[] }

export type Verdict = {
  // null when the system passes every check a keyed orbit has to
  reason: Rejection | null
  // counted from 0, where the checks can tell which body and when; a drift or escape with no
  // time was already there at the first sample, so it happened in the warm-up
  body_index: number | null
  time: number | null
}

export type Validation = {
  // the keystream's samples, which every integrator step of the same run from the first one on
  // passes through, to draw
  sample_times: number[]
  steps: SampledPositions
  verdict: Verdict
}

export type Extractor = 'raw' | 'hashed'

export type KeyedDeriveRequest = {
  system: BodyValues[]
  // 32 bytes as hex
  secret: string
  // 1e-6 when left out
  spread?: number
  // 16 bytes as hex
  nonce: string
}

// a keyed run next to its public one, from the runs the keystream came from
export type KeyedOrbit = {
  // both runs on the keystream's schedule, the public one recentered as keyed derivation runs it
  sample_times: number[]
  public_steps: SampledPositions
  keyed_steps: SampledPositions
  // phase space distance between the two at each sample
  separation: number[]
  keystream: string
  extractor: Extractor
  // sample i made keystream bytes i * bytes_per_sample up to the next sample's
  bytes_per_sample: number
}

export type KeyedDerivation = KeyedOrbit & {
  rejections: Rejection[]
  derive_seconds: number
}

export type KeyedEncryptRequest = KeyedDeriveRequest & { message: string }

export type Sealed = {
  // the format's header, which holds the nonce, spread and public system, after a one-time public
  // key in the public key format, then the message xored with the keystream, all as hex
  ciphertext: string
}

export type KeyedDecryptRequest = {
  // the nonce, spread and public system are in the ciphertext's header
  secret: string
  ciphertext: string
}

export type KeyedOpened = {
  plaintext: string
  // true when the bytes aren't utf-8, as a wrong key almost always gives, and plaintext is their hex
  hex: boolean
  // from the ciphertext's header, so the app can show the orbits it came from
  system: BodyValues[]
  spread: number
  nonce: string
}

export type PublicKeyEncryptRequest = {
  system: BodyValues[]
  // the recipient's, 32 bytes as hex
  public_key: string
  // 1e-6 when left out
  spread?: number
  message: string
}

export type PublicKeySealed = Sealed & {
  // from the secret key the one-time key makes, which never leaves the server
  orbit: KeyedDerivation
}

export type PublicKeyDecryptRequest = {
  // 32 bytes as hex; the one-time public key, nonce, spread and public system are in the
  // ciphertext's header
  private_key: string
  ciphertext: string
}

export type PublicKeyOpened = KeyedOpened & {
  // from the secret key the private key makes, which never leaves the server
  orbit: KeyedDerivation
}
