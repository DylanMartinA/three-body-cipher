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

// the heaviest body's radius, as a fraction of the orbit's radius
const LARGEST_BODY = 0.02

// equal density, so the radius goes as the cube root of the mass
export function bodyRadius(mass: number, heaviest: number, orbitRadius: number): number {
  return LARGEST_BODY * orbitRadius * Math.cbrt(mass / heaviest)
}

export function createBodies(
  masses: number[],
  tracks: number[][],
  colors: string[],
  orbitRadius: number,
): BodyMeshes[] {
  const heaviest = Math.max(...masses)
  return tracks.map((track, index) => {
    const radius = bodyRadius(masses[index], heaviest, orbitRadius)
    const sphere = new Mesh(
      new SphereGeometry(radius, 24, 16),
      new MeshBasicMaterial({ color: colors[index] }),
    )
    const geometry = new BufferGeometry()
    geometry.setAttribute('position', new Float32BufferAttribute(track, 3))
    const trail = new Line(geometry, new LineBasicMaterial({ color: colors[index] }))
    return { sphere, trail, track }
  })
}

// trails run from the first sample up to this one
export function placeBodies(bodies: BodyMeshes[], sampleIndex: number): void {
  for (const { sphere, trail, track } of bodies) {
    sphere.position.fromArray(track, 3 * sampleIndex)
    trail.geometry.setDrawRange(0, sampleIndex + 1)
  }
}

export function disposeBodies(bodies: BodyMeshes[]): void {
  for (const { sphere, trail } of bodies) {
    sphere.geometry.dispose()
    sphere.material.dispose()
    trail.geometry.dispose()
    trail.material.dispose()
  }
}
