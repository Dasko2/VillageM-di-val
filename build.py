#!/usr/bin/env python3
"""Fabrique le content mod Sunrise (.smod) à partir de config.toml et de nbt/."""
import json
import re
import sys
import tomllib
import zipfile
import zlib
from pathlib import Path

from nbt_butin import add_villager, fill_path, lower_door, raise_box, set_loot_table

NS = "village_medieval"
ROOT = Path(__file__).parent
POOLS = ["centre", "chemins", "fin_chemins", "batiments", "decorations"]

# Galeries dans la montagne : réserve -> pièces (nbt/montagne/<pièce>.nbt)
MONTAGNE_POOLS = {
    "entree": ["entree"],
    "acces": ["galeries_1arche"],
    "carrefour": ["carrefour"],
    "galeries": ["galeries_2arches", "galeries_2arches_trou", "galeries_milieu"],
}
MONTAGNE_BIOMES = [
    "minecraft:plains", "minecraft:meadow", "minecraft:forest", "minecraft:taiga",
    "minecraft:snowy_plains", "minecraft:savanna", "minecraft:windswept_hills",
]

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
loot: dict[str, dict] = {}  # [butin.<nom du nbt>] de config.toml
used_loot: set[str] = set()
inhabited: set[str] = set()  # [village] villageois de config.toml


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
    data = source.read_bytes()
    if source.stem in loot:
        table = clean(source.stem)
        data, count = set_loot_table(data, f"{NS}:chests/{table}")
        if count:
            add_loot_table(source.stem, table)
            used_loot.add(source.stem)
        else:
            print(f"Attention : [butin.{source.stem}] mais aucun coffre ni tonneau dans {source.name}")
            used_loot.add(source.stem)
    if source.stem in inhabited and source.parent.name == "batiments":
        data, spot = add_villager(data)
        if spot:
            print(f"Villageois dans {source.name} en {spot}")
        else:
            print(f"Attention : pas de place pour un villageois dans {source.name}")
    if source.parent.name == "batiments":
        data, moved = lower_door(data)
        if not moved:
            print(f"Attention : pas de bloc village:porte à y=1 dans {source.name}")
    files[path] = data


def number(value, what):
    """3 donne toujours 3 ; [2, 5] donne un nombre au hasard entre 2 et 5."""
    if isinstance(value, int) and value >= 0:
        return value
    if (isinstance(value, list) and len(value) == 2
            and all(isinstance(v, int) for v in value) and 0 <= value[0] <= value[1]):
        return {"type": "minecraft:uniform", "min": value[0], "max": value[1]}
    fail(f"{what} : écris un nombre (3) ou un intervalle ([2, 5])")


def add_loot_table(key, table):
    settings = loot[key]
    entries = []
    for item in settings.get("objets", []):
        weight = item.get("poids", 1)
        if not isinstance(weight, int) or weight < 1:
            fail(f"[butin.{key}] : « poids » doit être un entier d'au moins 1")
        if "objet" not in item:
            fail(f"[butin.{key}] : chaque ligne doit avoir « objet »")
        if item["objet"] == "rien":
            entries.append({"type": "minecraft:empty", "weight": weight})
            continue
        name = item["objet"] if ":" in item["objet"] else f"minecraft:{item['objet']}"
        entry = {"type": "minecraft:item", "name": name, "weight": weight}
        if "quantite" in item:
            entry["modifier"] = {"type": "minecraft:set_count",
                                 "count": number(item["quantite"], f"[butin.{key}] quantite")}
        entries.append(entry)
    if not entries:
        fail(f"[butin.{key}] : la liste « objets » est vide")
    put(f"data/{NS}/loot_table/chests/{table}.json", {
        "type": "minecraft:chest",
        "pools": [{"rolls": number(settings.get("tirages", [3, 6]), f"[butin.{key}] tirages"),
                   "entries": entries}],
    })


def element(location, projection, weight, extra=None):
    return {"weight": weight, "element": {
        "element_type": "minecraft:single_pool_element",
        "location": location,
        "projection": projection,
        "processors": "minecraft:empty",
        **(extra or {}),
    }}


def pool(name, elements, fallback="minecraft:empty"):
    if not elements:
        elements = [{"weight": 1, "element": {"element_type": "minecraft:empty_pool_element"}}]
    put(f"data/{NS}/worldgen/template_pool/{name}.json",
        {"fallback": fallback, "elements": elements})


def structure(name, start_pool, size, biomes, reach=80, adaptation="beard_thin", sink=0, extra=None):
    put(f"data/{NS}/tags/worldgen/biome/has/{name}.json", {"values": biomes})
    put(f"data/{NS}/worldgen/structure/{name}.json", {
        "type": "minecraft:jigsaw",
        "biomes": f"#{NS}:has/{name}",
        "step": "surface_structures",
        "spawn_overrides": {},
        "terrain_adaptation": adaptation,
        "start_pool": start_pool,
        "size": size,
        "start_height": {"absolute": -sink},
        "project_start_to_heightmap": "WORLD_SURFACE_WG",
        "max_distance_from_center": reach,
        "use_expansion_hack": False,
        **(extra or {}),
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
            if name in ("centre", "chemins", "fin_chemins") and village.get("chemins_continus", True):
                path = f"data/{NS}/structure/{location}.nbt"
                files[path] = fill_path(files[path])
            if is_path:
                path = f"data/{NS}/structure/{location}.nbt"
                files[path] = raise_box(files[path], 12)
            weight = int(weights.get(source.stem, 1))
            if not 1 <= weight <= 150:
                fail(f"poids de « {source.stem} » : entre 1 et 150")
            elements.append(element(f"{NS}:{location}",
                                    "terrain_matching" if is_path else "rigid", weight))
        empty = village.get("emplacements_vides", 0)
        if name == "batiments" and elements and empty:
            elements.append({"weight": empty,
                             "element": {"element_type": "minecraft:empty_pool_element"}})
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
    reach = village.get("rayon", 80)
    if not 16 <= reach <= 116:
        fail("rayon : entre 16 et 116")
    structure("village", f"{NS}:village/centre", size, biomes, reach)
    add_to_set("villages", "village")
    for target in replaced:
        remove_vanilla(target)
    print("Village : " + ", ".join(f"{len(found[p])} {p}" for p in POOLS))


def build_montagne(config):
    cfg = config.get("montagne", {})
    if not cfg.get("actif", True):
        return
    folder = ROOT / "nbt" / "montagne"
    sources = {p.stem: p for p in sorted(folder.glob("*.nbt"))}
    if "entree" not in sources:
        print("Montagne ignorée : pas de nbt/montagne/entree.nbt")
        return
    weights = cfg.get("poids", {})
    # Toute autre galerie « galeries_xxx.nbt » rejoint automatiquement la réserve des galeries
    known = {stem for stems in MONTAGNE_POOLS.values() for stem in stems}
    extra = [stem for stem in sources if stem.startswith("galeries_") and stem not in known]
    for stem, source in sources.items():
        add_template(source, f"montagne/{clean(stem)}")
    # Montagne qui se forme autour des galeries : le terrain est remonté (« bury ») sur
    # une distance de kernel_size/2 blocs ; devant l'entrée il est creusé pour laisser le passage.
    relief = cfg.get("relief_taille", 16)
    softness = cfg.get("relief_douceur", 30)
    if not (relief == 0 or 4 <= relief <= 40):
        fail("[montagne] relief_taille : 0 (pas de montagne) ou entre 4 et 40")
    if not 1 <= softness <= 200:
        fail("[montagne] relief_douceur : entre 1 et 200")

    def kernel(top):
        return {"sunrise:enhanced_terrain_adaptation": {
            "kernel_size": relief, "kernel_distance": softness,
            "top": top, "bottom": "none", "rigid_junctions": True, "inflate": True}}

    for name, stems in MONTAGNE_POOLS.items():
        stems = stems + (extra if name == "galeries" else [])
        elements = []
        for stem in stems:
            if stem not in sources:
                print(f"Attention : nbt/montagne/{stem}.nbt manque (réserve « {name} »)")
                continue
            weight = int(weights.get(stem, 1))
            if not 1 <= weight <= 150:
                fail(f"poids de « {stem} » : entre 1 et 150")
            piece_kernel = kernel("carve") if (relief and stem == "entree") else None
            elements.append(element(f"{NS}:montagne/{clean(stem)}", "rigid", weight, piece_kernel))
        pool(f"montagne/{name}", elements)
    for stem in sources:
        if stem not in known and stem not in extra:
            print(f"Attention : nbt/montagne/{stem}.nbt n'est dans aucune réserve")

    size = cfg.get("taille", 8)
    if not 1 <= size <= 20:
        fail("[montagne] taille : entre 1 et 20")
    reach = cfg.get("rayon", 80)
    if not 16 <= reach <= 116:
        fail("[montagne] rayon : entre 16 et 116")
    sink = cfg.get("enfoncement", 0)
    if not 0 <= sink <= 40:
        fail("[montagne] enfoncement : entre 0 et 40")
    spacing = cfg.get("espacement", 24)
    separation = cfg.get("separation", 8)
    if not 0 <= separation < spacing <= 4096:
        fail("[montagne] il faut 0 <= separation < espacement")
    biomes = cfg.get("biomes") or MONTAGNE_BIOMES
    structure("montagne", f"{NS}:montagne/entree", size, biomes, reach, adaptation="none", sink=sink,
              extra=kernel("bury") if relief else None)
    put(f"data/{NS}/worldgen/structure_set/montagne.json", {
        "structures": [{"structure": f"{NS}:montagne", "weight": 1}],
        "placement": {
            "type": "minecraft:random_spread",
            "salt": zlib.crc32(b"montagne") & 0x7FFFFFFF,
            "spacing": spacing,
            "separation": separation,
        },
    })
    print("Montagne : " + ", ".join(sorted(sources)))


def build_structures(config):
    used = set()
    for entry in config.get("structure", []):
        file = entry.get("fichier") or fail("un [[structure]] n'a pas de « fichier »")
        source = ROOT / "nbt" / "structures" / file
        if not source.is_file():
            fail(f"fichier introuvable : nbt/structures/{file}")
        name = clean(source.stem)
        if name in used or name in ("village", "montagne"):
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
    loot.update(config.get("butin", {}))
    inhabited.update(config.get("village", {}).get("villageois", []))
    build_village(config)
    build_montagne(config)
    build_structures(config)
    for key in sorted(set(loot) - used_loot):
        print(f"Attention : [butin.{key}] ne correspond à aucun .nbt utilisé")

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
