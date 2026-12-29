"""Opaque HTTPS tunnels. Only the credential-free helper has external networking."""

import asyncio
import ipaddress
import logging
import os
import socket
import ssl
from pathlib import Path

CHANNEL = Path("/run/egress/https.sock")
HOSTS = ("auth.openai.com", "chatgpt.com")
PORT = 18080


async def copy(source, destination):
    while data := await asyncio.wait_for(source.read(32768), 150):
        destination.write(data)
        await destination.drain()


async def relay(client, writer, upstream, remote):
    try:
        tasks = [asyncio.create_task(copy(client, remote)), asyncio.create_task(copy(upstream, writer))]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        remote.close()


async def local(client, writer):
    # This end runs on the isolated runner's loopback. It has no IP route out.
    try:
        await relay(client, writer, *await asyncio.open_unix_connection(CHANNEL))
    except OSError:
        pass
    finally:
        writer.close()


async def client_hello(reader, host):
    # Let OpenSSL parse the ClientHello. Never terminate TLS or send a proxy certificate.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    names = []

    def inspect(_connection, name, _context):
        names.append(name)
        return ssl.ALERT_DESCRIPTION_ACCESS_DENIED

    context.sni_callback = inspect
    incoming = ssl.MemoryBIO()
    parser = context.wrap_bio(incoming, ssl.MemoryBIO(), server_side=True)
    hello = bytearray()
    while len(hello) < 65536:
        data = await reader.read(8192)
        if not data:
            break
        hello.extend(data)
        incoming.write(data)
        try:
            parser.do_handshake()
        except ssl.SSLWantReadError:
            continue
        except ssl.SSLError:
            if names == [host]:
                return hello
        break
    raise ValueError("Unexpected TLS destination")


async def connect(client, writer):
    header = await client.readuntil(b"\r\n\r\n")
    method, authority, version = header.split(b"\r\n", 1)[0].decode("ascii").split(" ")
    if method != "CONNECT" or version not in ("HTTP/1.0", "HTTP/1.1") or authority not in {
        f"{host}:443" for host in HOSTS
    }:
        writer.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
        await writer.drain()
        return None
    host = authority.split(":")[0]
    writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
    await writer.drain()
    hello = await client_hello(client, host)
    addresses = await asyncio.get_running_loop().getaddrinfo(
        host, 443, family=socket.AF_INET, type=socket.SOCK_STREAM,
    )
    if not addresses:
        raise ValueError("Missing public address")
    for *_, (address, _) in addresses:
        ip = ipaddress.ip_address(address)
        if not ip.is_global or ip.is_multicast:
            raise ValueError("Non-public address")
    # Use the verified numeric address to avoid a second DNS lookup.
    upstream, remote = await asyncio.open_connection(addresses[0][4][0], 443)
    remote.write(hello)
    return upstream, remote


async def tunnel(client, writer):
    try:
        async with asyncio.timeout(15):
            pair = await connect(client, writer)
        if pair:
            await relay(client, writer, *pair)
    except (OSError, ValueError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
        pass
    finally:
        writer.close()


async def serve():
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    async with await asyncio.start_unix_server(tunnel, CHANNEL, limit=8192) as server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(serve())
