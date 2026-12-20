"""Local Mind Gym launcher. Own only the hub child, never the Bluetooth streams."""
import argparse
import asyncio
import os
from pathlib import Path
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
ORIGINS = {"http://localhost:8876", "http://127.0.0.1:8876"}


async def scan():
    from bleak import BleakScanner
    devices = await BleakScanner.discover(timeout=5)
    print(", ".join(sorted(d.name for d in devices if (d.name or "").startswith("Muse"))))


def app_for(python, directory):
    from aiohttp import web
    child = None
    lock = asyncio.Lock()

    async def stop():
        if child and child.returncode is None:
            child.terminate()
            try:
                await asyncio.wait_for(child.wait(), 2)
            except asyncio.TimeoutError:
                child.kill()
                await child.wait()

    async def launch():
        nonlocal child
        child = await asyncio.create_subprocess_exec(
            sys.executable, "-u", "hub.py", "--port", "8876", cwd=ROOT,
            env={**os.environ, "MINDGYM_SESSION": directory})

    async def lifecycle(app):
        await launch()
        try:
            yield
        finally:
            await stop()

    async def handle(request):
        origin = request.headers.get("Origin")
        if request.host != "127.0.0.1:9347" or origin not in ORIGINS:
            raise web.HTTPForbidden()
        headers = {"Access-Control-Allow-Origin": origin, "Vary": "Origin",
                   "Access-Control-Allow-Methods": "POST",
                   "Access-Control-Allow-Headers": "X-Mind-Gym"}
        def reply(message, status=200):
            return web.Response(text=message, headers=headers, status=status)
        if request.method == "OPTIONS":
            return reply("")
        if request.method != "POST" or request.headers.get("X-Mind-Gym") != "1":
            return reply("Invalid control request", 403)
        if lock.locked():
            return reply("Another action is in progress.", 409)
        async with lock:
            if request.path == "/restart":
                await stop()
                await launch()
                return reply("Restart requested. Waiting for hub data…")
            proc = await asyncio.create_subprocess_exec(
                python, str(Path(__file__).resolve()), "--scan", stdout=asyncio.subprocess.PIPE)
            try:
                output, _ = await asyncio.wait_for(proc.communicate(), 12)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
                return reply("Scan timed out.", 504)
            if proc.returncode:
                return reply("Bluetooth scan failed.", 503)
            names = output.decode().strip()
            return reply(("Nearby: " + names if names else "No Muse headsets advertising.") +
                         " Connected headsets may not appear.")

    app = web.Application()
    app.cleanup_ctx.append(lifecycle)
    for path in ("/restart", "/scan"):
        app.router.add_route("*", path, handle)
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--scan", action="store_true")
    parser.add_argument("--ble-python", default=sys.executable)
    args = parser.parse_args()
    if args.scan:
        asyncio.run(scan())
    else:
        from aiohttp import web
        with tempfile.TemporaryDirectory() as directory:
            web.run_app(app_for(str(Path(args.ble_python).absolute()), directory),
                        host="127.0.0.1", port=9347)
