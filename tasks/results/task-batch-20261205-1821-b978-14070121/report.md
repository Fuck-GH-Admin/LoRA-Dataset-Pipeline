# Worker Result — task-batch-20261205-1821-b978-14070121

- **Status:** submitted-ready (awaiting Coordinator acceptance)
- **Worker session:** `worker-gpt6-1796474545993-a5hradc-14070121`
- **Author:** おかゆゆゆ (`14070121`)
- **Package:** `14070121-6d171a36e982-0001`
- **Scope:** 5 works / 5 pages; all page keys covered exactly once
- **Pinned Manifest SHA-256:** `1b0278c673440d25b2c760b9c4f89acf6f271f89706bd4b9a10fea934db5fef5`
- **Danbooru vocabulary:** `danbooru-vocab-2026-12-03-v1`
- **Artifacts:** package `15928207237`, preflight `15928765304`

## Integrity and input validation

- Preflight Artifact outer ZIP CRC passed; task preflight status was successful.
- Ordinary Package Artifact outer CRC passed; embedded package report matched the fixed Manifest.
- Package volume count, order, names, sizes and SHA-256 values matched the Manifest.
- Recovered archive size and SHA-256 matched the fixed Manifest; inner ZIP CRC passed.
- All five manifest page paths were present; exactly five image members were found and extracted.
- All five images decoded successfully; extracted byte sizes and SHA-256 values matched the preflight image metadata.
- The pinned vocabulary compressed asset and decompressed SQLite SHA-256 values matched its release manifest; SQLite integrity check returned `ok`.

## Visual refinement

- All five pages are primarily urban scenery/cityscape; one page (74154201) is mixed because a large anonymous hooded figure shares the foreground with the city intersection.
- Camie v2 character/copyright hallucinations were rejected where the actual images contained no identifiable named character.
- The Armored Core setting tag is retained only on 73404012, supported by the paired Pixiv tags `AC` / `有澤重工` and the visible company signage.
- No named fictional characters were confirmed; all `characters` dictionaries are `{}` and all `character_identity_status` values are `none`.
- Small artist signatures on 79156761 and 79762223 do not meet the agreed large-watermark threshold; all five pages have `watermark.present=false`.

## Page-by-page results

### 73404012 — Industrial Zone
- Page key: `73404012:0`; primary focus: **scenery**
- Caption: A dense cyberpunk industrial district at night, with layered high-rise buildings, construction cranes, glowing signs and a large Arisawa Heavy Industries emblem fading into the haze.
- Tags: `scenery, cityscape, city, urban, cyberpunk, science_fiction, outdoors, building, architecture, skyscraper, industrial, crane_(machine), nightscape, fog, neon_lights, city_lights, sign, billboard, logo, original, armored_core, concept_art, highres, absurdres`
- Image SHA-256: `11fc1cb5f009183b02c7e1262f8422198839de9f2d24eb6a199b16621e8fd1e3`
- Unresolved source candidates: background, urban_sprawl

### 73543130 — Rain
- Page key: `73543130:0`; primary focus: **scenery**
- Caption: A rainy nighttime shopping-district intersection, with a glass high-rise covered in luminous advertisements, cars crossing the road and pedestrians holding umbrellas over a reflective crosswalk.
- Tags: `scenery, cityscape, city, urban, outdoors, building, architecture, skyscraper, street, road, crosswalk, shopping_district, rain, nightscape, cloudy_sky, neon_lights, city_lights, wet, wet_pavement, reflection, umbrella, holding_umbrella, billboard, sign, car, traffic_light, road_sign, people, original, concept_art, highres, absurdres`
- Image SHA-256: `add11b6157d92d8ebb7139bd9576ea21cfd41c5bf1a139b7f1e6852a80320de7`
- Unresolved source candidates: background, photobash

### 74154201 — Intersection
- Page key: `74154201:0`; primary focus: **mixed**
- Caption: A hooded figure with glowing cyan details stands in the foreground of a dense cyberpunk intersection, framed by tangled overhead cables, traffic signals, layered shop signs and a hovering motorcycle-like vehicle.
- Tags: `scenery, cityscape, city, urban, cyberpunk, science_fiction, fantasy, outdoors, building, architecture, street, road, intersection, crosswalk, overpass, fog, neon_lights, city_lights, glowing, sign, road_sign, power_lines, cable, car, motor_vehicle, motorcycle, flying, traffic_light, people, hood, hood_up, coat, from_behind, original, concept_art, highres, absurdres`
- Image SHA-256: `3d83658cbbfe2a507bc1565ede1c9ca17f825bdca4cda60b7dc964f7403fa434`
- Unresolved source candidates: background, urban_sprawl, 高収入求人情報バニラ

### 79156761 — Back Alley
- Page key: `79156761:0`; primary focus: **scenery**
- Caption: A dim, misty back alley beneath stacked walkways and staircases, with dense cables and air-conditioning units on the facades, scattered rubbish, a brightly lit convenience store and a few distant pedestrians.
- Tags: `scenery, cityscape, city, urban, cyberpunk, outdoors, building, architecture, back_alley, stairs, street, road, convenience_store, storefront, air_conditioner, fog, glowing, sign, power_lines, cable, trash_bag, trash_can, litter, bag, people, silhouette, original, concept_art, highres, absurdres`
- Image SHA-256: `c4475fd6ff83459298f56998bef3432931392678737e9682af57149ba91c6018`
- Unresolved source candidates: background, 風景10000users入り

### 79762223 — Industrial City
- Page key: `79762223:0`; primary focus: **scenery**
- Caption: A rain-soaked elevated pedestrian walkway in a dense cyberpunk city, with two red vending machines, metal railings, stairs, glowing signs and a hooded passerby beneath an umbrella.
- Tags: `scenery, cityscape, city, urban, cyberpunk, outdoors, building, architecture, stairs, railing, rain, nightscape, neon_lights, wet, wet_pavement, glowing, vending_machine, sign, power_lines, cable, umbrella, red_umbrella, holding_umbrella, people, hood, from_behind, original, concept_art, highres, absurdres`
- Image SHA-256: `d21ea359a87ba21ecb84ee853c3f06e99b4957cabcd2ad296ae83df2636c5665`
- Unresolved source candidates: background

## Unresolved and excluded source candidates

- `background` is deprecated/unmapped in the pinned vocabulary; the scene is represented by `scenery` and `cityscape`.
- `photobash` is not present in the pinned vocabulary and is a production technique rather than a visual content tag.
- `urban_sprawl` has no direct canonical tag; `urban` and `cityscape` are used instead.
- The Japanese recruitment-ad phrase on 74154201 is retained as source metadata, not converted into a content tag.
- `風景10000users入り` on 79156761 is a Pixiv popularity marker and is excluded from training tags.

## Output files

- `task.json`
- `refined.jsonl`
- `normalized.jsonl`
- `search_zh.jsonl`
- `checkpoint.json`
- `report.md`

The task is fully refined and ready for submission. It is not marked completed by the Worker; the claim will be changed to `submitted` after the result commit is verified.