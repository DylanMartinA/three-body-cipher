// the shapes in src/threebody/api.py

export type Health = { status: 'ok' }

export type DemoNonce = { name: string; nonce: string }

// seeds go by name only; a nonce is public, so its hex comes along
export type DemoKeys = { seeds: string[]; nonces: DemoNonce[] }

export type DemoKey = { demo_seed: string; demo_nonce: string }

// seed is 32 bytes and nonce 16, both as hex
export type HexKey = { seed: string; nonce: string }

export type Key = DemoKey | HexKey

export type SeedKey = { demo_seed: string } | { seed: string }

export type BodyValues = {
  mass: number
  x: number
  y: number
  z: number
  vx: number
  vy: number
  vz: number
}

export type BodyField = keyof BodyValues

export type SampledPositions = {
  times: number[]
  // one flat list per body: x, y and z at each time in turn
  positions: number[][]
}

export type Rejection = 'unbound' | 'stall' | 'drift' | 'escape' | 'leaving'

export type Extractor = 'raw' | 'hashed'

export type DeriveRequest = { key: Key }

export type Derivation = {
  bodies: BodyValues[]
  trajectory: SampledPositions
  // every integrator step of the same run from the first sample on, to draw
  steps: SampledPositions
  keystream: string
  extractor: Extractor
  // sample i made keystream bytes i * bytes_per_sample up to the next sample's
  bytes_per_sample: number
  rejections: Rejection[]
  derive_seconds: number
}

export type RunRequest = ({ preset: string } | { bodies: BodyValues[] }) & { nudge?: number }

export type Nudge = {
  // counted from 0, so body_index 0 is the first body
  body_index: number
  field: BodyField
  amount: number
}

export type TwinRun = {
  bodies: BodyValues[]
  nudge: Nudge
  original: SampledPositions
  nudged: SampledPositions
  separation: number[]
}

export type EncryptRequest = { key: Key; message: string }

// hex of the nonce, then the message xored with the keystream
export type Sealed = { ciphertext: string }

export type DecryptRequest = { key: SeedKey; ciphertext: string }

// hex is true when the bytes aren't utf-8 and plaintext holds their hex
export type Opened = { plaintext: string; hex: boolean }
