/** `npm run dev:functions`: serves the Vercel functions of api/ next to the site, so
 * the planner and the chat can be tried without publishing. The keys come from the
 * terminal (GROQ_API_KEYS, GEMINI_API_KEY); they are never sent to the browser. */
import type { IncomingMessage, ServerResponse } from 'node:http';
import type { Plugin } from 'vite';

const ROUTES: Record<string, string> = { '/api/plan': '/api/plan.ts', '/api/chat': '/api/chat.ts', '/health': '/api/health.ts' };

async function readBody(req: IncomingMessage): Promise<unknown> {
  const parts: Buffer[] = [];
  for await (const part of req) parts.push(part as Buffer);
  try { return JSON.parse(Buffer.concat(parts).toString('utf8')); } catch { return undefined; }
}

/** Adds the two shortcuts that Vercel gives to the response. */
function withShortcuts(res: ServerResponse) {
  return Object.assign(res, {
    status(code: number) { res.statusCode = code; return res; },
    json(body: unknown) { res.setHeader('Content-Type', 'application/json'); res.end(JSON.stringify(body)); return res; },
  });
}

export function vercelFunctions(): Plugin {
  return {
    name: 'ikm-vercel-functions',
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        const file = ROUTES[(req.url ?? '').split('?')[0]];
        if (!file) return next();
        process.env.SITE_URL ||= `http://localhost:${server.config.server.port}`;
        try {
          const { default: handler } = await server.ssrLoadModule(file);
          await handler(Object.assign(req, { body: await readBody(req) }), withShortcuts(res));
        } catch (e) {
          // The person cancelled or left the page: nobody is waiting for an answer.
          if (!req.destroyed) next(e);
        }
      });
    },
  };
}
