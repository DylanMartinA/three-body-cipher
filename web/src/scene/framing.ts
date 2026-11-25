import { Vector3 } from 'three'
import type { SampledPositions } from '../api/types'

export type Region = { center: Vector3; radius: number }

// pixels along the edges that floating controls cover
export type Insets = { left: number; right: number; bottom: number }

// the share of the bodies' time left out at each end of every axis, so a body that wanders far
// for a moment doesn't shrink the rest of the orbit to a dot
const TRIM = 0.05

// where the bodies spend most of their time over every run drawn: the box each axis spans once
// TRIM of their time is left out at either end, out to the farthest step inside it. It never
// reaches past the full extent. The drawn steps are thinned by distance, so each counts for half
// the time to its neighbors
export function regionOf(runs: SampledPositions[]): Region {
  const axes: number[][] = [[], [], []]
  const weights: number[] = []
  for (const { times, positions } of runs) {
    const last = times.length - 1
    for (const track of positions) {
      for (let index = 0; index <= last; index += 1) {
        for (let axis = 0; axis < 3; axis += 1) axes[axis].push(track[3 * index + axis])
        weights.push((times[Math.min(index + 1, last)] - times[Math.max(index - 1, 0)]) / 2)
      }
    }
  }
  const spans = axes.map((values) => trimmedSpan(values, weights))
  const center = new Vector3(...spans.map(([low, high]) => (low + high) / 2))
  const point = new Vector3()
  let radius = 0
  for (let index = 0; index < weights.length; index += 1) {
    const inside = spans.every(([low, high], axis) => {
      const value = axes[axis][index]
      return value >= low && value <= high
    })
    if (!inside) continue
    point.set(axes[0][index], axes[1][index], axes[2][index])
    radius = Math.max(radius, point.distanceTo(center))
  }
  return { center, radius }
}

// the values TRIM and 1 - TRIM of the way through the total weight
function trimmedSpan(values: number[], weights: number[]): [number, number] {
  const order = values
    .map((_, index) => index)
    .sort((first, second) => values[first] - values[second])
  const total = weights.reduce((sum, weight) => sum + weight, 0)
  const reached: number[] = []
  let running = 0
  for (const index of order) {
    running += weights[index]
    reached.push(running)
  }
  const at = (share: number) =>
    values[
      order[
        Math.max(
          reached.findIndex((sum) => sum >= share * total),
          0,
        )
      ]
    ]
  return [at(TRIM), at(1 - TRIM)]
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
  const tanHorizontal = (tanHalf * (width - insets.left - insets.right)) / fullHeight
  return radius / Math.sin(Math.atan(Math.min(tanVertical, tanHorizontal)))
}
