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


# ───────────── Villageois ─────────────
BAD_FLOOR = ("air", "fence", "wall", "slab", "trapdoor", "carpet", "leaves", "water", "lava",
             "magma", "campfire", "cactus", "jigsaw", "bed", "door", "pane", "lantern", "chain")
WORKSTATIONS = ("fletching_table", "smithing_table", "cartography_table", "grindstone", "composter",
                "lectern", "loom", "barrel", "smoker", "blast_furnace", "stonecutter", "cauldron",
                "water_cauldron", "brewing_stand")


def add_villager(raw):
    """Ajoute un villageois à l'intérieur, ou près du bloc de métier. Renvoie (fichier, position ou None).

    Cherche deux blocs d'air sur un sol, sous un toit et entourés de murs.
    """
    data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
    name, pos = _read(data, 1, 8)
    root, _ = _read(data, pos, data[0])
    palette = [state[b"id"][1].decode().removeprefix("minecraft:")
               for state in root[b"palette"][1][1]]
    cells = {}
    for block in root[b"blocks"][1][1]:
        at = tuple(struct.unpack(">i", v)[0] for v in block[b"pos"][1][1])
        cells[at] = palette[struct.unpack(">i", block[b"state"][1])[0]]
    size_x, size_y, size_z = (struct.unpack(">i", v)[0] for v in root[b"size"][1][1])

    def full(at):
        return cells.get(at, "air") not in ("air", "structure_void")

    def enclosed(x, y, z):
        return all(
            any(full((x + dx * i, y, z + dz * i)) or full((x + dx * i, y + 1, z + dz * i))
                for i in range(1, max(size_x, size_z)))
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))
        )

    spots = [
        (x, y, z) for (x, y, z), block in cells.items()
        if block == "air" and cells.get((x, y + 1, z)) == "air"
        and not any(word in cells.get((x, y - 1, z), "air") for word in BAD_FLOOR)
        and any(full((x, above, z)) for above in range(y + 2, size_y))
        and enclosed(x, y, z)
    ]
    if not spots:  # bâtiment en plein air : à côté du bloc de métier
        spots = [
            (x + dx, y, z + dz)
            for (x, y, z), block in cells.items() if block in WORKSTATIONS
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))
            if cells.get((x + dx, y, z + dz)) == "air" and cells.get((x + dx, y + 1, z + dz)) == "air"
            and not any(word in cells.get((x + dx, y - 1, z + dz), "air") for word in BAD_FLOOR)
        ]
    if not spots:
        return raw, None
    x, y, z = min(spots, key=lambda s: (s[1], abs(s[0] - size_x / 2) + abs(s[2] - size_z / 2), s))
    entity = {
        b"pos": (9, (6, [struct.pack(">d", v) for v in (x + 0.5, float(y), z + 0.5)])),
        b"blockPos": (9, (3, [struct.pack(">i", v) for v in (x, y, z)])),
        b"nbt": (10, {b"id": (8, b"minecraft:villager")}),
    }
    others = root[b"entities"][1][1] if b"entities" in root else []
    root[b"entities"] = (9, (10, [*others, entity]))
    output = bytes([data[0]]) + _write(8, name) + _write(data[0], root)
    return gzip.compress(output, mtime=0), (x, y, z)


# ───────────── Boîte des chemins ─────────────
def raise_box(raw, height):
    """Agrandit vers le haut la zone réservée par une pièce, sans ajouter de bloc.

    Un chemin d'un bloc de haut ne « voit » pas une maison posée un peu plus haut
    sur une pente, et la traverse.
    """
    data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
    name, pos = _read(data, 1, 8)
    root, _ = _read(data, pos, data[0])
    size = root[b"size"][1][1]
    size[1] = struct.pack(">i", max(height, struct.unpack(">i", size[1])[0]))
    output = bytes([data[0]]) + _write(8, name) + _write(data[0], root)
    return gzip.compress(output, mtime=0)
