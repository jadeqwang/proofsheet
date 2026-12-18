// Local static server for the interactive set viewer (layout/viewer.html). Localhost only.
//   node layout/serve_viewer.mjs [port]        (default 8790) -> http://127.0.0.1:8790/viewer.html?set=mtest
import { serve } from './serve.mjs';
const port = Number(process.argv[2] || process.env.VIEWER_PORT || 8790);
await serve(port);
console.log(`viewer: http://127.0.0.1:${port}/viewer.html?set=mtest`);
