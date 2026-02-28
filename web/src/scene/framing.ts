// distance at which a sphere of this radius just fits the narrower of the two fields of view
export function fitDistance(radius: number, verticalFovDegrees: number, aspect: number): number {
  const halfVertical = (verticalFovDegrees * Math.PI) / 360
  const halfHorizontal = Math.atan(Math.tan(halfVertical) * aspect)
  return radius / Math.sin(Math.min(halfVertical, halfHorizontal))
}
