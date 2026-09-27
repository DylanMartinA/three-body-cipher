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
