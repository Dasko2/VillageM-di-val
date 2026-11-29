#!/usr/bin/env python3
"""Fabrique le content mod Sunrise (.smod) à partir de config.toml et de nbt/."""
import json
import re
import sys
import tomllib
import zipfile
import zlib
from pathlib import Path

NS = "village_medieval"
ROOT = Path(__file__).parent
POOLS = ["centre", "chemins", "fin_chemins", "batiments", "decorations"]

# cible : (structure_set vanilla, tag has_structure, biomes par défaut)
TARGETS = {
    "village_plains": ("villages", "village_plains", ["plains", "meadow"]),
    "village_desert": ("villages", "village_desert", ["desert"]),
    "village_savanna": ("villages", "village_savanna", ["savanna"]),
    "village_snowy": ("villages", "village_snowy", ["snowy_plains"]),
    "village_taiga": ("villages", "village_taiga", ["taiga"]),
    "pillager_outpost": ("pillager_outposts", "pillager_outpost",
                         ["desert", "plains", "savanna", "snowy_plains", "taiga", "grove"]),
    "desert_pyramid": ("desert_pyramids", "desert_pyramid", ["desert"]),
    "igloo": ("igloos", "igloo", ["snowy_taiga", "snowy_plains", "snowy_slopes"]),
    "jungle_pyramid": ("jungle_temples", "jungle_temple", ["jungle", "bamboo_jungle"]),
    "swamp_hut": ("swamp_huts", "swamp_hut", ["swamp"]),
    "mansion": ("woodland_mansions", "woodland_mansion", ["dark_forest", "pale_garden"]),
}

files: dict[str, bytes] = {}


def fail(message):
    sys.exit(f"ERREUR : {message}")


def put(path, data):
    files[path] = json.dumps(data, indent=2).encode()


def clean(name):
    """Nom de fichier accepté par Minecraft."""
    result = re.sub(r"[^a-z0-9_.-]", "_", name.lower())
    if result != name:
        print(f"Note : « {name} » est renommé « {result} » dans le mod")
    return result


def add_template(source, name):
    path = f"data/{NS}/structure/{name}.nbt"
    if path in files:
        fail(f"deux fichiers donnent le même nom : {name}")
    files[path] = source.read_bytes()


def element(location, projection, weight):
    return {"weight": weight, "element": {
        "element_type": "minecraft:single_pool_element",
        "location": location,
        "projection": projection,
        "processors": "minecraft:empty",
    }}


def pool(name, elements, fallback="minecraft:empty"):
    if not elements:
        elements = [{"weight": 1, "element": {"element_type": "minecraft:empty_pool_element"}}]
    put(f"data/{NS}/worldgen/template_pool/{name}.json",
        {"fallback": fallback, "elements": elements})


def structure(name, start_pool, size, biomes):
    put(f"data/{NS}/tags/worldgen/biome/has/{name}.json", {"values": biomes})
    put(f"data/{NS}/worldgen/structure/{name}.json", {
        "type": "minecraft:jigsaw",
        "biomes": f"#{NS}:has/{name}",
        "step": "surface_structures",
        "spawn_overrides": {},
        "terrain_adaptation": "beard_thin",
        "start_pool": start_pool,
        "size": size,
        "start_height": {"absolute": 0},
        "project_start_to_heightmap": "WORLD_SURFACE_WG",
        "max_distance_from_center": 80,
        "use_expansion_hack": False,
    })


def add_to_set(set_name, name):
    put(f"data/{NS}/worldgen/structure_set/added/{name}.json", {
        "sunrise:add_to": f"minecraft:{set_name}",
        "structures": [{"structure": f"{NS}:{name}", "weight": 1}],
    })


def remove_vanilla(target):
    tag = TARGETS[target][1]
    put(f"data/minecraft/tags/worldgen/biome/has_structure/{tag}.json",
        {"replace": True, "values": []})


def full_biomes(names):
    return [f"minecraft:{n}" for n in names]


def build_village(config):
    village = config.get("village", {})
    if not village.get("actif", True):
        return
    found = {p: sorted((ROOT / "nbt" / "village" / p).glob("*.nbt")) for p in POOLS}
    if not found["centre"]:
        print("Village ignoré : aucun .nbt dans nbt/village/centre/ "
              "(les villages de base restent en place)")
        return

    weights = village.get("poids", {})
    rigid_paths = set(village.get("chemins_rigides", []))
    for name in POOLS:
        elements = []
        for source in found[name]:
            piece = clean(source.stem)
            location = f"village/{name}/{piece}"
            add_template(source, location)
            is_path = name in ("chemins", "fin_chemins") and source.stem not in rigid_paths
            weight = int(weights.get(source.stem, 1))
            if not 1 <= weight <= 150:
                fail(f"poids de « {source.stem} » : entre 1 et 150")
            elements.append(element(f"{NS}:{location}",
                                    "terrain_matching" if is_path else "rigid", weight))
        fallback = f"{NS}:village/fin_chemins" if name == "chemins" else "minecraft:empty"
        pool(f"village/{name}", elements, fallback)

    replaced = village.get("remplace", [])
    for target in replaced:
        if not target.startswith("village_") or target not in TARGETS:
            fail(f"village inconnu dans « remplace » : {target}")
    biomes = village.get("biomes") or full_biomes(
        sorted({b for t in (replaced or ["village_plains"]) for b in TARGETS[t][2]}))
    size = village.get("taille", 6)
    if not 1 <= size <= 20:
        fail("taille : entre 1 et 20")
    structure("village", f"{NS}:village/centre", size, biomes)
    add_to_set("villages", "village")
    for target in replaced:
        remove_vanilla(target)
    print("Village : " + ", ".join(f"{len(found[p])} {p}" for p in POOLS))


def build_structures(config):
    used = set()
    for entry in config.get("structure", []):
        file = entry.get("fichier") or fail("un [[structure]] n'a pas de « fichier »")
        source = ROOT / "nbt" / "structures" / file
        if not source.is_file():
            fail(f"fichier introuvable : nbt/structures/{file}")
        name = clean(source.stem)
        if name in used or name == "village":
            fail(f"nom de structure déjà pris : {name}")
        used.add(name)
        add_template(source, f"structures/{name}")
        pool(f"structures/{name}", [element(f"{NS}:structures/{name}", "rigid", 1)])
        mode = entry.get("mode")
        if mode == "spawn":
            biomes = entry.get("biomes") or ["minecraft:plains"]
            spacing = entry.get("espacement", 32)
            separation = entry.get("separation", 8)
            if not 0 <= separation < spacing <= 4096:
                fail(f"{file} : il faut 0 <= separation < espacement")
            put(f"data/{NS}/worldgen/structure_set/{name}.json", {
                "structures": [{"structure": f"{NS}:{name}", "weight": 1}],
                "placement": {
                    "type": "minecraft:random_spread",
                    "salt": zlib.crc32(name.encode()) & 0x7FFFFFFF,
                    "spacing": spacing,
                    "separation": separation,
                },
            })
        elif mode == "remplacer":
            target = entry.get("cible")
            if target not in TARGETS:
                fail(f"{file} : cible inconnue « {target} » (voir le README)")
            set_name, _, defaults = TARGETS[target]
            biomes = entry.get("biomes") or full_biomes(defaults)
            add_to_set(set_name, name)
            remove_vanilla(target)
        else:
            fail(f"{file} : mode doit être « spawn » ou « remplacer »")
        structure(name, f"{NS}:structures/{name}", 1, biomes)
        print(f"Structure {file} : {mode}")

    for source in sorted((ROOT / "nbt" / "structures").glob("*.nbt")):
        if clean(source.stem) not in used:
            print(f"Attention : {source.name} n'a pas de bloc [[structure]] dans config.toml")


def main():
    with open(ROOT / "config.toml", "rb") as handle:
        config = tomllib.load(handle)
    version = config.get("mod", {}).get("version", "0.1.0")
    build_village(config)
    build_structures(config)

    files["sunrise-mod.toml"] = "\n".join([
        f'id = "{NS}"',
        'name = "Village Médiéval"',
        f'version = "{version}"',
        'description = "Village aléatoire et structures personnalisées"',
        'authors = ["Dasko2"]',
        'side = "both"',
        'api = "0.2"',
        'capabilities = ["registries"]',
        "",
    ]).encode()

    output = ROOT / "build" / f"{NS}.smod"
    output.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, data in sorted(files.items()):
            archive.writestr(path, data)
    print(f"Mod créé : {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
