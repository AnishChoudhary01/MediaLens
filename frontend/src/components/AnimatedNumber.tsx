import { useEffect, useState } from 'react'
import { animate, useReducedMotion } from 'motion/react'

export default function AnimatedNumber({ value }: { value: number | null }) {
  const [shown, setShown] = useState(value ?? 0)
  const reduced = useReducedMotion()
  useEffect(() => {
    if (value === null) return
    const controls = animate(0, value, {
      duration: reduced ? 0 : 0.65,
      ease: 'easeOut',
      onUpdate: (v) => setShown(Math.round(v)),
    })
    return () => controls.stop()
  }, [value, reduced])
  return (
    <>
      <span className="sr-only">{value === null ? 'Unavailable' : value}</span>
      <span aria-hidden="true">{value === null ? '—' : shown}</span>
    </>
  )
}
