"""Transfer a monochrome frame in four bounded, independently encoded blocks."""

from base64 import b64encode
from hashlib import blake2s

BLOCK_SIZE = 12_000
BLOCK_COUNT = 4


def pack_bits(data: bytes) -> bytes:
    out = bytearray()
    start = 0
    while start < len(data):
        end = start + 1
        while end < min(start + 128, len(data)) and data[end] == data[start]:
            end += 1
        if end - start >= 3:
            out.extend((257 - (end - start), data[start]))
        else:
            while end < min(start + 128, len(data)):
                if end + 2 < len(data) and data[end] == data[end + 1] == data[end + 2]:
                    break
                end += 1
            out.append(end - start - 1)
            out.extend(data[start:end])
        start = end
    return bytes(out)


def frame_attributes(pixels: bytes, quarter: int, *, request_id: str | None = None) -> tuple[str, dict[str, str]]:
    if len(pixels) != BLOCK_SIZE * BLOCK_COUNT:
        raise ValueError("Expected an 800×480 monochrome image")
    digest = blake2s(pixels, digest_size=6)
    if request_id is not None:
        digest.update(bytes.fromhex(request_id))
    identifier = digest.hexdigest()
    parts = {}
    for part in range(BLOCK_COUNT):
        start = part * BLOCK_SIZE
        encoded = b64encode(pack_bits(pixels[start:start + BLOCK_SIZE])).decode("ascii")
        parts[f"part_{part}"] = f"{identifier}:{quarter:08x}:{encoded}"
    return identifier, parts
