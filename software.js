// Alternative render.js for studio.py --software. Keep one request in flight.
const views = ['front', 'side', 'top', 'wide']
let selected = 0
export function preset(index) { selected = index }
export function draw() {} // Camera updates run independently of the state stream.

async function paint(id, name) {
  const response = await fetch('/camera/' + name, {cache: 'no-store', signal: AbortSignal.timeout(10000)})
  if (!response.ok) throw new Error('Camera HTTP ' + response.status)
  const frame = await createImageBitmap(await response.blob())
  try {
    const canvas = document.getElementById(id)
    if (canvas.width !== frame.width || canvas.height !== frame.height) {
      canvas.width = frame.width
      canvas.height = frame.height
    }
    canvas.getContext('2d').drawImage(frame, 0, 0)
  } finally {
    frame.close()
  }
}

async function refresh() {
  let delay = 100
  try {
    if (!document.hidden) {
      await paint('view', views[selected])
      await paint('wrist', 'wrist')
      document.getElementById('view').style.opacity = '1'
    }
  } catch (error) {
    console.warn(error)
    document.getElementById('view').style.opacity = '.35'
    delay = 1000
  }
  setTimeout(refresh, delay)
}

export async function init() {
  await paint('view', views[selected])
  await paint('wrist', 'wrist')
  setTimeout(refresh, 100)
}
