/** Loads a page afresh, so that nothing of the previous account stays in memory. Its own file so that tests can watch it. */
export const leave = (path: string) => window.location.assign(path)
