import {
  BufferGeometry,
  Float32BufferAttribute,
  Line,
  LineBasicMaterial,
  Mesh,
  MeshBasicMaterial,
  SphereGeometry,
} from 'three'

export type BodyMeshes = {
  sphere: Mesh<SphereGeometry, MeshBasicMaterial>
  trail: Line<BufferGeometry, LineBasicMaterial>
  track: number[]
}

// one run's bodies, placed by the times of its own steps
export type Orbit = { bodies: BodyMeshes[]; times: number[] }

// the heaviest body's radius, as a fraction of the orbit's radius
const LARGEST_BODY = 0.02
// how much of its color a faint orbit keeps against the background, so the bright one reads as the
// one that counts
const FAINT_SHARE = 0.3
// after the grid and before the bright orbit, which is never hidden by a faint one
export const FAINT_ORDER = -1

// equal density, so the radius goes as the cube root of the mass
export function bodyRadius(mass: number, heaviest: number, orbitRadius: number): number {
  return LARGEST_BODY * orbitRadius * Math.cbrt(mass / heaviest)
}

// solid rather than see-through, since a see-through trail that retraces itself, as a periodic
// orbit's does, adds up to full strength. Mixed on the hex channels, as the blending was
export function faintColor(color: string, background: string): string {
  const channels = [1, 3, 5].map((start) => {
    const [own, behind] = [color, background].map((hex) =>
      parseInt(hex.slice(start, start + 2), 16),
    )
    return Math.round(behind + FAINT_SHARE * (own - behind))
  })
  return `#${channels.map((channel) => channel.toString(16).padStart(2, '0')).join('')}`
}

// a faint orbit's colors come from faintColor
export function createOrbit(
  masses: number[],
  times: number[],
  tracks: number[][],
  colors: string[],
  orbitRadius: number,
  faint: boolean,
): Orbit {
  const heaviest = Math.max(...masses)
  const depth = { depthWrite: !faint }
  const bodies = tracks.map((track, index) => {
    const radius = bodyRadius(masses[index], heaviest, orbitRadius)
    const sphere = new Mesh(
      new SphereGeometry(radius, 24, 16),
      new MeshBasicMaterial({ color: colors[index], ...depth }),
    )
    const geometry = new BufferGeometry()
    geometry.setAttribute('position', new Float32BufferAttribute(track, 3))
    const trail = new Line(geometry, new LineBasicMaterial({ color: colors[index], ...depth }))
    if (faint) sphere.renderOrder = trail.renderOrder = FAINT_ORDER
    return { sphere, trail, track }
  })
  return { bodies, times }
}

// the latest step at or before the time, so bodies are only ever where the run put them
export function stepIndex(times: number[], time: number): number {
  let low = 0
  let high = times.length - 1
  while (low < high) {
    const middle = Math.ceil((low + high) / 2)
    if (times[middle] <= time) low = middle
    else high = middle - 1
  }
  return low
}

// trails run from the first step up to the one placed
export function placeOrbit(orbit: Orbit, time: number): void {
  const index = stepIndex(orbit.times, time)
  for (const { sphere, trail, track } of orbit.bodies) {
    sphere.position.fromArray(track, 3 * index)
    trail.geometry.setDrawRange(0, index + 1)
  }
}

export function disposeOrbit(orbit: Orbit): void {
  for (const { sphere, trail } of orbit.bodies) {
    sphere.geometry.dispose()
    sphere.material.dispose()
    trail.geometry.dispose()
    trail.material.dispose()
  }
}
