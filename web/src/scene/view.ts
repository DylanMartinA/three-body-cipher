import { Color, GridHelper, PerspectiveCamera, Scene, Vector3, WebGLRenderer } from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { fitDistance } from './framing'

export type Region = { center: Vector3; radius: number }

export type OrbitView = {
  renderer: WebGLRenderer
  scene: Scene
  camera: PerspectiveCamera
  controls: OrbitControls
  grid: GridHelper
  region: Region
}

const FIELD_OF_VIEW = 40
const FRAME_MARGIN = 1.1
const GRID_DIVISIONS = 20
// from the -y side, about 50 degrees above the xy plane
const VIEW_DIRECTION = new Vector3(0, -0.8, 1).normalize()

export function createView(canvas: HTMLCanvasElement, region: Region): OrbitView {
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
  const view = { renderer, scene, camera, controls, grid, region }
  resizeView(view, canvas.clientWidth, canvas.clientHeight)
  resetCamera(view)
  return view
}

export function resizeView(view: OrbitView, width: number, height: number): void {
  view.renderer.setSize(width, height, false)
  view.camera.aspect = width / height
  view.camera.updateProjectionMatrix()
}

export function resetCamera(view: OrbitView): void {
  const { camera, controls, region } = view
  const distance = FRAME_MARGIN * fitDistance(region.radius, camera.fov, camera.aspect)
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
  grid.position.set(region.center.x, region.center.y, region.center.z - region.radius)
  return grid
}

function cssValue(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}
