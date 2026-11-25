import { Color, GridHelper, PerspectiveCamera, Scene, Vector2, Vector3, WebGLRenderer } from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import type { SampledPositions } from '../api/types'
import {
  FAINT_ORDER,
  type Orbit,
  createOrbit,
  disposeOrbit,
  faintColor,
  placeOrbit,
} from './bodies'
import { type Insets, type Region, fitDistance, regionOf } from './framing'

export type OrbitView = {
  renderer: WebGLRenderer
  scene: Scene
  camera: PerspectiveCamera
  controls: OrbitControls
  grid: GridHelper
  region: Region
  insets: Insets
  orbits: Orbit[]
}

// a run's steps to draw, faint when another orbit is the one that counts
export type Drawn = { steps: SampledPositions; faint: boolean }

const FIELD_OF_VIEW = 40
const FRAME_MARGIN = 1.1
const GRID_DIVISIONS = 20
// from the -y side, about 50 degrees above the xy plane
const VIEW_DIRECTION = new Vector3(0, -0.8, 1).normalize()

export function createView(canvas: HTMLCanvasElement, region: Region, insets: Insets): OrbitView {
  const renderer = new WebGLRenderer({ canvas, antialias: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  const scene = new Scene()
  scene.background = new Color(cssValue('--color-background'))
  const camera = new PerspectiveCamera(FIELD_OF_VIEW)
  // simulation z is up, so the planar presets lie flat above the grid
  camera.up.set(0, 0, 1)
  const controls = new OrbitControls(camera, canvas)
  const grid = gridUnder(region)
  scene.add(grid)
  const view = { renderer, scene, camera, controls, grid, region, insets, orbits: [] }
  resizeView(view, canvas.clientWidth, canvas.clientHeight, insets)
  resetCamera(view)
  return view
}

export function resizeView(view: OrbitView, width: number, height: number, insets: Insets): void {
  const { renderer, camera } = view
  view.insets = insets
  renderer.setSize(width, height, false)
  // render a view as big as the canvas plus the insets, shifted so its center sits in the middle
  // of the part the controls leave uncovered
  const shift = insets.right - insets.left
  const fullWidth = width + Math.abs(shift)
  const fullHeight = height + insets.bottom
  camera.aspect = fullWidth / fullHeight
  camera.setViewOffset(fullWidth, fullHeight, Math.max(shift, 0), insets.bottom, width, height)
  camera.updateProjectionMatrix()
}

// leaves the camera where it is, so editing doesn't move it; resetCamera frames every orbit drawn
export function showOrbits(view: OrbitView, masses: number[], drawn: Drawn[]): void {
  const region = regionOf(drawn.map(({ steps }) => steps))
  clearOrbits(view)
  const colors = masses.map((_, index) => cssValue(`--color-body-${index + 1}`))
  const background = cssValue('--color-background')
  const faintColors = colors.map((color) => faintColor(color, background))
  view.orbits = drawn.map(({ steps, faint }) =>
    createOrbit(
      masses,
      steps.times,
      steps.positions,
      faint ? faintColors : colors,
      region.radius,
      faint,
    ),
  )
  for (const orbit of view.orbits) {
    for (const { sphere, trail } of orbit.bodies) view.scene.add(sphere, trail)
  }
  view.scene.remove(view.grid)
  view.grid.dispose()
  view.grid = gridUnder(region)
  view.scene.add(view.grid)
  view.region = region
}

export function clearOrbits(view: OrbitView): void {
  for (const orbit of view.orbits) {
    for (const { sphere, trail } of orbit.bodies) view.scene.remove(sphere, trail)
    disposeOrbit(orbit)
  }
  view.orbits = []
}

export function showTime(view: OrbitView, time: number): void {
  for (const orbit of view.orbits) placeOrbit(orbit, time)
}

export function resetCamera(view: OrbitView): void {
  const { renderer, camera, controls, region, insets } = view
  const size = renderer.getSize(new Vector2())
  const distance = FRAME_MARGIN * fitDistance(region.radius, camera.fov, size.x, size.y, insets)
  camera.near = region.radius / 100
  camera.far = region.radius * 1000
  camera.updateProjectionMatrix()
  camera.position.copy(region.center).addScaledVector(VIEW_DIRECTION, distance)
  controls.target.copy(region.center)
  controls.update()
}

export function renderView(view: OrbitView): void {
  view.renderer.render(view.scene, view.camera)
}

function gridUnder(region: Region): GridHelper {
  const color = cssValue('--color-grid')
  const grid = new GridHelper(4 * region.radius, GRID_DIVISIONS, color, color)
  // GridHelper lies in xz, so turn it into the xy plane
  grid.rotation.x = Math.PI / 2
  // a faint orbit writes no depth, so the grid goes down first
  grid.renderOrder = FAINT_ORDER - 1
  grid.position.set(region.center.x, region.center.y, region.center.z - region.radius)
  return grid
}

function cssValue(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}
