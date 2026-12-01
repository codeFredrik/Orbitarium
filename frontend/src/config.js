// Runtime API base. Empty by default so requests stay same-origin; set
// VITE_API_BASE at build time to point the frontend at another backend.
export const API_BASE = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '');

export function apiUrl(path) {
  return API_BASE + path;
}
