import { useLayoutEffect, useRef, type ComponentProps } from 'react'

/** Brings its children in, one after another, the first time it is scrolled into view. Without script, or with reduced motion, they are simply there. */
export function Reveal({ className = '', ...props }: ComponentProps<'div'>) {
  const ref = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const element = ref.current!
    if (!('IntersectionObserver' in window) || matchMedia('(prefers-reduced-motion: reduce)').matches) return
    if (element.getBoundingClientRect().top < innerHeight) return // already on screen: hiding it now would flicker
    element.dataset.waiting = ''
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry?.isIntersecting) return
      delete element.dataset.waiting
      element.dataset.shown = ''
      observer.disconnect()
    }, { rootMargin: '0px 0px -10% 0px' })
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  return <div ref={ref} className={'reveal ' + className} {...props} />
}
