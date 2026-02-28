import './style.css'
import { Vector3 } from 'three'
import { createView, renderView, resetCamera, resizeView } from './scene/view'
import { createBar } from './ui/bar'

const canvas = document.getElementById('scene') as HTMLCanvasElement
const bar = document.getElementById('bar') as HTMLElement

// about the size of the preset orbits
const view = createView(canvas, { center: new Vector3(), radius: 2 })
createBar(bar, { onResetView: () => resetCamera(view) })

window.addEventListener('resize', () => resizeView(view, window.innerWidth, window.innerHeight))

function frame(): void {
  renderView(view)
  requestAnimationFrame(frame)
}
requestAnimationFrame(frame)
