"""Serve a private live Heart Lab tab for one already-connected Mac sensor."""
import asyncio
import json
from pathlib import Path
import secrets
import sys
import time

import CoreBluetooth as cb
from bleak import BleakClient
from bleak.backends.device import BLEDevice
from bleak.backends.corebluetooth.CentralManagerDelegate import CentralManagerDelegate


async def main(name):
    manager = CentralManagerDelegate()
    await asyncio.sleep(1)
    peripherals = manager.central_manager.retrieveConnectedPeripheralsWithServices_(
        [cb.CBUUID.UUIDWithString_("180D")])
    p = next((p for p in peripherals if p.name() == name), None)
    if p is None:
        sys.exit("Connect the monitor first.")
    device = BLEDevice(str(p.identifier().UUIDString()), name, (p, manager))
    key = secrets.token_urlsafe(24)
    clients = set()
    last = time.monotonic()

    def broadcast(_, data):
        msg = b'data: ' + json.dumps(list(data)).encode() + b'\n\n'
        for q in clients:
            if not q.full():
                q.put_nowait(msg)

    async def handle(reader, writer):
        nonlocal last
        q = asyncio.Queue(8)
        try:
            headers = (await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 5)).decode('latin1')
            path = headers.split(' ')[1]
            if f'\r\nhost: 127.0.0.1:{port}\r\n' not in headers.lower():
                return
            if path == '/heart':
                body = Path(__file__).with_name('heart.html').read_bytes()
                kind = 'text/html; charset=utf-8'
            elif secrets.compare_digest(path, '/stream/'+key):
                body = b': ready\n\n'
                kind = 'text/event-stream'
            else:
                writer.write(b'HTTP/1.1 404 Not Found\r\nConnection: close\r\n\r\n')
                return
            writer.write(f'HTTP/1.1 200 OK\r\nContent-Type: {kind}\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nConnection: close\r\n\r\n'.encode()+body)
            await writer.drain()
            if kind == 'text/event-stream':
                clients.add(q)
                while not reader.at_eof():
                    try:
                        writer.write(await asyncio.wait_for(q.get(), 3))
                    except asyncio.TimeoutError:
                        writer.write(b': ping\n\n')
                    await asyncio.wait_for(writer.drain(), 4)
                    last = time.monotonic()
        except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, ValueError, IndexError):
            pass
        finally:
            clients.discard(q)
            writer.close()

    async with BleakClient(device) as client:
        await client.start_notify('2a37', broadcast)
        async with await asyncio.start_server(handle, '127.0.0.1', 0) as server:
            port = server.sockets[0].getsockname()[1]
            print(f'http://127.0.0.1:{port}/heart#live={key}', flush=True)
            while client.is_connected and time.monotonic()-last < 120:
                await asyncio.sleep(2)


if __name__ == '__main__':
    asyncio.run(main(sys.argv[1]))
