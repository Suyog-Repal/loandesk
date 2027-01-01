import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router'
import '@fontsource-variable/instrument-sans'
import '@fontsource-variable/source-serif-4'
import './styles.css'
import { createRouter } from './App'

createRoot(document.getElementById('root')!).render(<StrictMode><RouterProvider router={createRouter()} /></StrictMode>)
