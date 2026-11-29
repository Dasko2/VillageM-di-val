"""Lit un .nbt de structure et relie ses coffres et tonneaux à une table de butin."""
import gzip
import struct

CONTAINERS = {"minecraft:chest", "minecraft:trapped_chest", "minecraft:barrel"}
NUMBERS = {1: ">b", 2: ">h", 3: ">i", 4: ">q", 5: ">f", 6: ">d"}
ARRAYS = {7: 1, 11: 4, 12: 8}  # taille d'un élément


def _read(data, pos, kind):
    if kind in NUMBERS:
        size = struct.calcsize(NUMBERS[kind])
        return data[pos:pos + size], pos + size
    if kind == 8:  # texte : octets gardés tels quels
        end = pos + 2 + struct.unpack_from(">H", data, pos)[0]
        return data[pos + 2:end], end
    if kind in ARRAYS:
        end = pos + 4 + struct.unpack_from(">i", data, pos)[0] * ARRAYS[kind]
        return data[pos:end], end
    if kind == 9:
        item, count = struct.unpack_from(">bi", data, pos)
        pos += 5
        values = []
        for _ in range(count):
            value, pos = _read(data, pos, item)
            values.append(value)
        return (item, values), pos
    if kind == 10:
        compound = {}
        while data[pos] != 0:
            child = data[pos]
            name, pos = _read(data, pos + 1, 8)
            value, pos = _read(data, pos, child)
            compound[name] = (child, value)
        return compound, pos + 1
    raise ValueError(f"type NBT inconnu : {kind}")


def _write(kind, value):
    if kind in NUMBERS or kind in ARRAYS:
        return value
    if kind == 8:
        return struct.pack(">H", len(value)) + value
    if kind == 9:
        item, values = value
        return struct.pack(">bi", item, len(values)) + b"".join(_write(item, v) for v in values)
    return b"".join(
        bytes([child]) + _write(8, name) + _write(child, v)
        for name, (child, v) in value.items()
    ) + b"\0"


def set_loot_table(raw, table):
    """Renvoie (nouveau fichier, nombre de coffres modifiés)."""
    data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
    name, pos = _read(data, 1, 8)
    root, _ = _read(data, pos, data[0])
    changed = 0
    for block in root[b"blocks"][1][1]:
        if b"nbt" not in block:
            continue
        entity = block[b"nbt"][1]
        if entity.get(b"id", (8, b""))[1].decode() not in CONTAINERS:
            continue
        entity.pop(b"Items", None)
        entity.pop(b"LootTableSeed", None)
        entity[b"LootTable"] = (8, table.encode())
        changed += 1
    output = bytes([data[0]]) + _write(8, name) + _write(data[0], root)
    return gzip.compress(output, mtime=0), changed
