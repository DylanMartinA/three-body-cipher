import type { BodyValues, Extractor, Rejection, SampledPositions, Validation } from '../api/types'

// what scripts/export_static.py writes to public/static-data, every key in it published on purpose

export type PreparedOrbit = { spread: number; nonce: string; file: string }

export type PreparedSystem = {
  id: string
  name: string
  system: BodyValues[]
  public_file: string
  keyed: PreparedOrbit[]
  // the demo key's orbit at the default spread, with the wrong key in its place
  wrong_key: PreparedOrbit
}

export type PublicKeyExample = {
  private_key: string
  public_key: string
  system_id: string
  spread: number
  file: string
  ciphertext: string
}

export type SiteIndex = {
  demo_key: string
  wrong_key: string
  spreads: number[]
  systems: PreparedSystem[]
  public_key: PublicKeyExample
}

// a keyed run on the sample times of its system's public file
export type KeyedRun = {
  keyed_steps: SampledPositions
  separation: number[]
  keystream: string
  extractor: Extractor
  bytes_per_sample: number
  rejections: Rejection[]
}

export const LOAD_FAILED = 'Could not load the prepared orbits'

const loaded = new Map<string, Promise<unknown>>()

export function loadIndex(): Promise<SiteIndex> {
  return load('index.json')
}

export function loadPublic(system: PreparedSystem): Promise<Validation> {
  return load(system.public_file)
}

export function loadKeyed(orbit: PreparedOrbit | PublicKeyExample): Promise<KeyedRun> {
  return load(orbit.file)
}

// each file once, when it is first wanted; one that failed is fetched again next time
function load<T>(file: string): Promise<T> {
  let pending = loaded.get(file)
  if (pending === undefined) {
    pending = fetchJson(file)
    pending.catch(() => loaded.delete(file))
    loaded.set(file, pending)
  }
  return pending as Promise<T>
}

async function fetchJson(file: string): Promise<unknown> {
  let response: Response
  try {
    response = await fetch(`${import.meta.env.BASE_URL}static-data/${file}`)
  } catch {
    throw new Error(LOAD_FAILED)
  }
  if (!response.ok) throw new Error(LOAD_FAILED)
  return response.json()
}
