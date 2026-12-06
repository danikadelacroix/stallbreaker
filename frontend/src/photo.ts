const LIMIT_BYTES = 300 * 1024
const LONGEST_SIDE = 1280

function open(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const address = URL.createObjectURL(file)
    const picture = new Image()
    picture.onload = () => { URL.revokeObjectURL(address); resolve(picture) }
    picture.onerror = () => { URL.revokeObjectURL(address); reject(new Error('That file is not a picture this browser can open.')) }
    picture.src = address
  })
}

/** Shrink a picture before it is sent: longest side 1280 px, JPEG, at most 300 KB (spec 140 rule 5). Answers it as base64. */
export async function shrink(file: File): Promise<string> {
  const picture = await open(file)
  let side = LONGEST_SIDE
  for (let attempt = 0; attempt < 6; attempt++) {
    const scale = Math.min(1, side / Math.max(picture.naturalWidth, picture.naturalHeight, 1))
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(picture.naturalWidth * scale))
    canvas.height = Math.max(1, Math.round(picture.naturalHeight * scale))
    const pen = canvas.getContext('2d')
    if (!pen) throw new Error('This browser cannot prepare a photo.')
    pen.fillStyle = '#fff'  // a see-through picture gets a white ground, not a black one
    pen.fillRect(0, 0, canvas.width, canvas.height)
    pen.drawImage(picture, 0, 0, canvas.width, canvas.height)
    for (const quality of [0.82, 0.68, 0.5]) {
      const data = canvas.toDataURL('image/jpeg', quality).split(',')[1] ?? ''
      if (data && data.length * 0.75 <= LIMIT_BYTES) return data
    }
    side = Math.round(side * 0.75)
  }
  throw new Error('That picture could not be made small enough to send.')
}
