# Village Médiéval — mod pour Sunrise

Content mod (sans code) : village aléatoire à la place des villages de base, et tes propres structures `.nbt`.

## Utiliser

1. Mets tes `.nbt` dans `nbt/` (noms en minuscules, sans espaces ni accents).
2. Règle `config.toml`.
3. Envoie sur GitHub. Onglet **Actions** → dernier passage → télécharge `village_medieval` et dézippe.
4. Copie `village_medieval.smod` dans le dossier `sunrise-mods/` du jeu (à côté de `options.txt`).
5. Dans `sunrise-mods.txt` (même dossier qu'`options.txt`), ajoute la ligne `mod.village_medieval:true`.
6. Va dans des chunks **jamais explorés** (ou crée un nouveau monde).

Test dans le jeu : `/locate structure village_medieval:village`

| Dossier | Contenu |
|---|---|
| `nbt/village/centre/` | pièce de départ (place, puits, église). **Obligatoire** |
| `nbt/village/chemins/` | chemins avec et sans charrette, virages, croisements |
| `nbt/village/fin_chemins/` | petits bouts de chemin qui ferment le village |
| `nbt/village/batiments/` | maisons, forge, etc. |
| `nbt/village/decorations/` | lampadaires, charrettes posées à part… |
| `nbt/structures/` | structures indépendantes |

## Galeries dans la montagne

Dossier `nbt/montagne/`, réglages dans `[montagne]` de `config.toml`. Test : `/locate structure village_medieval:montagne`

| Fichier | Rôle | Réserve cible de ses puzzles |
|---|---|---|
| `entree.nbt` | départ, 1 puzzle côté intérieur | `village_medieval:montagne/acces` |
| `galeries_1arche.nbt` | relie l'entrée au carrefour (2 puzzles) | `village_medieval:montagne/carrefour` |
| `carrefour.nbt` | 4 sorties | `.../galeries` (et `minecraft:empty` côté 1 arche) |
| `galeries_2arches.nbt`, `galeries_2arches_trou.nbt` | suite des galeries (2 puzzles) | `village_medieval:montagne/galeries` |
| `galeries_milieu.nbt` | arche au milieu, deux bouts vides (comme `galeries_1arche`, mais la suite va dans `galeries`) | `village_medieval:montagne/galeries` |

Noms des puzzles : un bout **avec arche** (l'arche est collée au bord) a Nom `village_medieval:bout_arche` et Nom de la cible `village_medieval:bout_vide`.
Un bout **vide** (de l'air avant l'arche) a Nom `village_medieval:bout_vide` et Nom de la cible `village_medieval:bout_arche`.
Ainsi un bout avec arche ne se raccorde qu'à un bout vide, jamais arche-arche ni vide-vide.
Pour que l'écart entre deux arches reste de 15 partout : sur un bout avec arche, le centre de l'arche est à 1 bloc du bord ; sur un bout vide, à 13 blocs (1 + 13 + 1 = 15). Se transforme en : `minecraft:air`.
Tout nouveau `galeries_xxx.nbt` rejoint tout seul la réserve `galeries` (poids dans `[montagne.poids]`).
La fin d'une galerie s'arrête net contre la roche, sans bouchon.
Elles n'apparaissent que dans les vraies montagnes du jeu (`biomes` de `[montagne]`), creusées dans la roche.
Un biome à toi n'est pas possible sans code : Sunrise ne place un biome de mod dans le monde que par du code,
et le relief ne dépend jamais du biome.
Réglages pour qu'elles restent dans la montagne : `taille` (nombre de pièces), `rayon` (distance max) et `enfoncement`.

## Blocs puzzle (jigsaw)

Obtenir : `/give @s minecraft:jigsaw` et `/give @s minecraft:structure_block` (créatif, commandes activées).

Un bloc puzzle a une **face avant** (la flèche). Il doit être **sur le bord de la zone enregistrée**, flèche vers **l'extérieur**.
Laisse « Type de jointure » et les priorités par défaut.

Champs : **Réserve cible** (Target pool), **Nom** (Name), **Nom de la cible** (Target name), **Se transforme en** (Turns into).

| Où | Nom | Nom de la cible | Réserve cible | Se transforme en |
|---|---|---|---|---|
| **A.** Centre, à chaque départ de rue | `village:sortie` | `village:entree` | `village_medieval:village/chemins` | bloc du chemin |
| **B.** Chemin, au bout d'arrivée (un seul) | `village:entree` | `minecraft:empty` | `minecraft:empty` | bloc du chemin |
| **C.** Chemin, à chaque autre bout (suite, virage, croisement) | `village:sortie` | `village:entree` | `village_medieval:village/chemins` | bloc du chemin |
| **D.** Chemin, sur le côté, face à un emplacement de maison | `village:emplacement` | `village:porte` | `village_medieval:village/batiments` | bloc du chemin |
| **E.** Bâtiment, devant la porte (un seul) | `village:porte` | `minecraft:empty` | `minecraft:empty` | bloc du sol devant la porte |
| **F.** Chemin, endroit d'une décoration (facultatif) | `village:deco_place` | `village:deco` | `village_medieval:village/decorations` | bloc du chemin |
| **G.** Décoration, sur son bord | `village:deco` | `minecraft:empty` | `minecraft:empty` | bloc voulu |

Un bout de chemin de `fin_chemins/` n'a qu'un bloc **B**.

Vu de dessus (`>` = sens de la flèche) :

```
            D (flèche vers le haut)
      +-----^---------------+
  < B |   chemin            | C >
      +---------------v-----+
                      D (flèche vers le bas)

      +----------+
      | bâtiment |
      |          |
      +----E-----+
           v   (la porte regarde le chemin)
```

### À quelle hauteur ?

Pour des constructions faites **sur** l'herbe :

- **Bâtiment** : enregistre à partir de la première couche posée sur l'herbe. Le bloc **E** est dans cette couche la plus basse.
- **Chemin** (incrusté **dans** l'herbe) : la couche la plus basse de la zone est celle du chemin ; les blocs B, C, D sont dans cette couche. Une charrette est au-dessus.
- **Centre** : la couche la plus basse enregistrée s'enfonce dans le sol. Inclus donc la couche d'herbe/chemin ; les blocs A sont dans cette couche.

Si ton chemin est posé sur l'herbe au lieu d'être incrusté, il remplacera quand même la couche d'herbe.

### Pièges

- Les chemins suivent le relief colonne par colonne : une charrette peut se déformer sur une pente. Laisse `chemins_rigides` vide : un chemin rigide risque de se retrouver un bloc trop haut.
- Si un bâtiment dépasse devant son bloc E (toit, escalier), le bloc E doit être tout au bord de la zone enregistrée, sinon la pièce ne se pose pas.
- Il faut assez de place de chaque côté : deux pièces ne peuvent pas se chevaucher.
- N'enregistre pas les lignes rouges de ton terrain de construction.

## Enregistrer un `.nbt`

1. Pose un bloc de structure à un coin, mode **Enregistrer** (Save).
2. Nom : par exemple `maison_simple`. Règle la position relative et la taille (48×48×48 maximum).
3. **Enregistrer**. Le fichier est dans `saves/<monde>/generated/minecraft/structures/maison_simple.nbt`
   (selon la version, le dossier peut s'appeler `structure`).
4. Copie-le dans le bon dossier de `nbt/`.

Astuce : active « Afficher les blocs invisibles ». L'air enregistré creuse le terrain ; remplace par `structure_void` là où le terrain doit rester.

## Butin des coffres

Dans `config.toml`, ajoute un bloc `[butin.NOM]` pour le fichier `NOM.nbt` (exemples à la fin du fichier).
Pose tes coffres ou tonneaux avant d'enregistrer ; rien d'autre à faire.
Les noms d'objets sont ceux de `/give`. Le butin se génère à la première ouverture, dans les nouveaux chunks.

## Autres structures

Mets le fichier dans `nbt/structures/` et ajoute un bloc `[[structure]]` dans `config.toml` (exemples dedans).
Aucun bloc puzzle n'est nécessaire.

- `mode = "spawn"` : apparaît en plus du reste.
- `mode = "remplacer"` + `cible` : `village_plains`, `village_desert`, `village_savanna`, `village_snowy`,
  `village_taiga`, `pillager_outpost`, `desert_pyramid`, `igloo`, `jungle_pyramid`, `swamp_hut`, `mansion`.

Les structures de remplacement gardent la fréquence de l'original. Une structure `village_*` remplacée ici
partage les emplacements avec ton village : retire-la alors de `remplace` dans `[village]`.
Une structure remplacée ne contient que ce qu'il y a dans ton `.nbt` (pas les monstres spéciaux de l'originale).
