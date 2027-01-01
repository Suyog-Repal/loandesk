import { createBrowserRouter, Link } from 'react-router'
import { Shell } from './components/Shell'
import { ApplicationFile } from './pages/ApplicationFile'
import { Applications } from './pages/Applications'
import { Dashboard } from './pages/Dashboard'
import { Landing } from './pages/Landing'
import { LendingPolicy } from './pages/LendingPolicy'
import { NewApplication } from './pages/NewApplication'
import { SignIn } from './pages/SignIn'

function NotFound() {
  return <><h1 className="text-3xl font-semibold tracking-tight">Page not found</h1>
    <p className="mt-2 text-soft">The address may be wrong. <Link to="/dashboard" className="font-semibold text-plum underline underline-offset-4">Go to the dashboard</Link></p></>
}

function Crash() {
  return <main className="mx-auto max-w-prose px-6 py-20"><h1 className="text-2xl font-semibold">This page stopped working</h1>
    <p className="mt-2 mb-5 text-soft">Your applications are saved. Reload the page to continue.</p>
    <a href="/dashboard" className="font-semibold text-plum underline underline-offset-4">Reload LoanDesk</a></main>
}

export const routes = [{ path: '/', element: <Landing />, errorElement: <Crash /> }, { path: '/sign-in', element: <SignIn />, errorElement: <Crash /> }, {
  element: <Shell />, errorElement: <Crash />, children: [
    { path: '/dashboard', element: <Dashboard /> },
    { path: '/applications', element: <Applications /> },
    { path: '/applications/new', element: <NewApplication /> },
    { path: '/applications/:id', element: <ApplicationFile /> },
    { path: '/policy', element: <LendingPolicy /> },
    { path: '*', element: <NotFound /> },
  ],
}]
export const createRouter = () => createBrowserRouter(routes)
