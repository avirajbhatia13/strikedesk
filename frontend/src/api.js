// Single tiny fetch layer. VITE_API_URL is set for a deployed backend;
// defaults to the local FastAPI dev server.
const API = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

async function handle(res) {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* non-JSON error body — keep statusText */
    }
    throw new Error(detail);
  }
  return res.json();
}

export const apiGet = (path) => fetch(`${API}${path}`).then(handle);

export const apiPost = (path, body) =>
  fetch(`${API}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }).then(handle);
