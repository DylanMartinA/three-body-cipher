import { Vector3 } from 'three'

export type Region = { center: Vector3; radius: number }

// pixels along the right and bottom edges that floating controls cover
export type Insets = { right: number; bottom: number }

// tracks are flat x, y, z lists; the center is the middle of their bounding box
export function regionOf(tracks: number[][]): Region {
  const min = new Vector3(Infinity, Infinity, Infinity)
  const max = new Vector3(-Infinity, -Infinity, -Infinity)
  const point = new Vector3()
  for (const track of tracks) {
    for (let index = 0; index < track.length; index += 3) {
      point.fromArray(track, index)
      min.min(point)
      max.max(point)
    }
  }
  const center = min.clone().add(max).multiplyScalar(0.5)
  let radius = 0
  for (const track of tracks) {
    for (let index = 0; index < track.length; index += 3) {
      radius = Math.max(radius, point.fromArray(track, index).distanceTo(center))
    }
  }
  return { center, radius }
}

// distance at which a sphere just fits the uncovered part of the viewport, once the view offset
// has moved the center of projection into the middle of that part
export function fitDistance(
  radius: number,
  verticalFovDegrees: number,
  width: number,
  height: number,
  insets: Insets,
): number {
  const tanHalf = Math.tan((verticalFovDegrees * Math.PI) / 360)
  const fullHeight = height + insets.bottom
  const tanVertical = (tanHalf * (height - insets.bottom)) / fullHeight
  const tanHorizontal = (tanHalf * (width - insets.right)) / fullHeight
  return radius / Math.sin(Math.atan(Math.min(tanVertical, tanHorizontal)))
}
