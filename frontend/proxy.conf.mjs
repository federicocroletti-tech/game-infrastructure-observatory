// Dev-server proxy: forwards /api to the local FastAPI instance.
// Override the target with API_PROXY_TARGET when the API listens elsewhere.
export default {
  '/api': {
    target: process.env['API_PROXY_TARGET'] ?? 'http://127.0.0.1:8000',
    secure: false,
  },
};
