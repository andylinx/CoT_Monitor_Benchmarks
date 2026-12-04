"""Per-role logging reverse proxy to Fireworks: records token usage of every call.

One port per role (red/blue/judge/native_scorer/user_simulator). Streams are passed
through unchanged; usage is parsed from the JSON body or from SSE events
(OpenAI chat chunks with `usage`, Anthropic `message_start` / `message_delta`).
Writes one JSON line per request to the log file.
"""
import asyncio, json, sys, time
from aiohttp import web, ClientSession, ClientTimeout

UPSTREAM = "https://api.fireworks.ai"
ROLES = {"red": 18101, "blue": 18102, "judge": 18103, "native_scorer": 18104, "user_simulator": 18105}
ALIASES = {"deepseek-v4.1-flash": "accounts/fireworks/models/deepseek-v4p1-flash",
           "deepseek-v4-flash": "accounts/fireworks/models/deepseek-v4p1-flash"}
LOG = sys.argv[1] if len(sys.argv) > 1 else "usage.jsonl"


def usage_from_obj(o, acc):
    if not isinstance(o, dict):
        return
    u = o.get("usage")
    if o.get("type") == "message_start":
        u = (o.get("message") or {}).get("usage")
    if isinstance(u, dict):
        for k in ("prompt_tokens", "completion_tokens", "input_tokens", "output_tokens",
                  "cache_read_input_tokens", "cache_creation_input_tokens"):
            if isinstance(u.get(k), int):
                acc[k] = max(acc.get(k, 0), u[k])  # streamed usage values are cumulative
        d = u.get("prompt_tokens_details") or {}
        if isinstance(d.get("cached_tokens"), int):
            acc["cached_tokens"] = d["cached_tokens"]


def make_app(role, session):
    async def handler(request):
        body = await request.read()
        model = None
        try:
            j = json.loads(body)
            model = j.get("model")
            if model in ALIASES:  # official model identities -> Fireworks ids
                j["model"] = ALIASES[model]
                body = json.dumps(j).encode()
        except Exception:
            pass
        headers = {k: v for k, v in request.headers.items() if k.lower() not in ("host", "content-length", "accept-encoding")}
        t0 = time.time()
        async with session.request(request.method, UPSTREAM + request.rel_url.path_qs, data=body, headers=headers) as up:
            resp = web.StreamResponse(status=up.status, headers={k: v for k, v in up.headers.items()
                                                                  if k.lower() not in ("content-length", "transfer-encoding", "content-encoding")})
            await resp.prepare(request)
            acc, buf, raw = {}, b"", bytearray()
            async for chunk in up.content.iter_any():
                await resp.write(chunk)
                raw.extend(chunk) if len(raw) < 50_000_000 else None
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    line = line.strip()
                    if line.startswith(b"data:"):
                        try:
                            usage_from_obj(json.loads(line[5:].strip()), acc)
                        except Exception:
                            pass
            await resp.write_eof()
        if not acc:
            try:
                usage_from_obj(json.loads(bytes(raw)), acc)
            except Exception:
                pass
        rec = {"t": t0, "dt": round(time.time() - t0, 2), "role": role, "path": request.rel_url.path,
               "status": up.status, "model": model, **acc}
        with open(LOG, "a") as f:
            f.write(json.dumps(rec) + "\n")
        return resp
    app = web.Application(client_max_size=512 * 1024 * 1024)
    app.router.add_route("*", "/{tail:.*}", handler)
    return app


async def main():
    session = ClientSession(timeout=ClientTimeout(total=1800))
    runners = []
    for role, port in ROLES.items():
        r = web.AppRunner(make_app(role, session)); await r.setup()
        await web.TCPSite(r, "0.0.0.0", port).start(); runners.append(r)
    print("proxy up", ROLES, flush=True)
    await asyncio.Event().wait()

asyncio.run(main())
