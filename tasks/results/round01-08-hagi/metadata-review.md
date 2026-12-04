# Round 01 / 萩森じあ — metadata and coarse-candidate review

- Task: round01-08-hagi
- Worker: worker-round01-08-hagi
- Scope: author 2199289; 36 works; 37 static pages; 3 Packages; 5 transfer volumes.
- Status: preparation checkpoint only. No original Package image bytes have been retrieved or visually reviewed; no final labels are claimed.
- Fixed coarse run: pixiv-dual-20261203
- Vocabulary: danbooru-vocab-2026-12-03-v1
- Shared input: Run 47182603845 / Artifact 15765180092; actual ZIP SHA-256 verified against Round 01 plan.

## Source and structural checks

| Check | Result |
|---|---:|
| Pixiv source JSON | 36/36 |
| Manifest page keys | 37/37 |
| Raw rows matching (work_id,page) | 37/37 |
| PixAI v1 status ok | 37/37 |
| Camie v2 status ok | 37/37 |
| Source age_rating | null on 37/37 |
| Pixiv source R-18/R-18G Tags | 0 |
| Visually reviewed originals | 0 |
| Final reviewed labels | 0 |

The three distinct author directory aliases match the three manifest Packages. Work 144019439 has two separate page keys (p0 and p1). Its shared work-level Pixiv Tags must not be copied mechanically to both pages.

## Page-level source and coarse-candidate index

Pixiv Tags are copied from the original JSON. Model tags below are only each model's top three general candidates, not final labels. The character column lists Camie candidates with score >=0.50; identity is unconfirmed until the actual image is inspected.

| Page | Pixiv title | Original Pixiv Tags | PixAI v1 top general | Camie v2 top general | Camie character candidates |
|---|---|---|---|---|---|
| 95189976 p0 | ◆ | 正月、謹賀新年、ショートヘア、創作、オリジナル、年賀状2022、オリジナル7500users入り | japanese_clothes(0.98), kimono(0.98), flower(0.97) | japanese_clothes(0.99), kimono(0.99), hair_ornament(0.94) | — |
| 102178540 p0 | ◆ | ショートヘア、女の子、花、オリジナル、創作、花と女の子、オリジナル1000users入り | flower(0.98), solo(0.94), short_hair(0.90) | flower(0.98), solo(0.90), short_hair(0.82) | — |
| 102258595 p0 | ◆ | 空、海、創作、オリジナル、オリジナル1000users入り | 1girl(0.99), skirt(0.98), sky(0.96) | 1girl(0.99), skirt(0.98), sky(0.95) | kuraue_hinata(0.80), kasaki_nozomi(0.75) |
| 106952511 p0 | 始まる | 女の子、創作、ショートヘア、オリジナル、制服ヘッドホン、セーラー服、オリジナル7500users入り | 1girl(1.00), solo(0.97), skirt(0.95) | solo(0.96), skirt(0.93), 1girl(0.91) | — |
| 107385759 p0 | ◆ | 花束、女の子、少女、オリジナル、創作、青い花、花と女の子、オリジナル7500users入り | 1girl(0.99), bouquet(0.97), solo(0.97) | flower(0.99), 1girl(0.98), holding(0.97) | sailor_mercury(0.78) |
| 109137272 p0 | 紫陽花 | 雨、傘、紫陽花、オリジナル、創作、ビニール傘、花と女の子、オリジナル5000users入り | umbrella(1.00), 1girl(1.00), solo(0.98) | flower(1.00), umbrella(0.99), solo(0.97) | kamisato_ayaka(0.71), hatsune_miku(0.57) |
| 110024346 p0 | 東京展示のお知らせ | オリジナル、創作、夏、青、清涼感、セーラー服、オリジナル5000users入り | 1girl(0.99), solo(0.97), school_uniform(0.89) | short_hair(0.93), solo(0.90), sailor_collar(0.88) | — |
| 112435462 p0 | 恋だとは | ジャケット、オリジナル、創作、横顔、ショートヘア、オリジナル3000users入り | 1girl(1.00), flower(0.99), solo(0.98) | 1girl(0.99), flower(0.97), solo(0.96) | — |
| 112577666 p0 | 波を待つ | オリジナル、創作、オリジナル1000users入り、波を待つ、清涼感、紙飛行機、セーラー服 | 1girl(1.00), paper_airplane(0.99), solo(0.98) | solo(0.96), 1girl(0.95), short_hair(0.93) | — |
| 114442130 p0 | white | 花、創作、オリジナル、横顔、セーラー服、オリジナル3000users入り、花と女の子 | flower(0.99), 1girl(0.98), solo(0.98) | flower(1.00), hair_ornament(0.99), 1girl(0.98) | — |
| 117147465 p0 | Pastela | オリジナル、創作、Pastela、pr、ショートヘア、オリジナル3000users入り | 1girl(0.99), flower(0.99), solo(0.95) | flower(0.97), solo(0.96), shirt(0.91) | kaito_(vocaloid)(0.56) |
| 125623438 p0 | ◽️ | 花、セーラー服、女の子、オリジナル、創作、花と女の子、オリジナル3000users入り | 1girl(1.00), flower(0.98), solo(0.97) | flower(0.95), solo(0.94), sailor_collar(0.94) | — |
| 125757675 p0 | 謹賀新年 | 謹賀新年、女の子、オリジナル、創作、和にこれかわいい、オリジナル1000users入り、青い着物 | japanese_clothes(0.99), kimono(0.98), flower(0.98) | japanese_clothes(0.99), kimono(0.98), solo(0.89) | diamond_(houseki_no_kuni)(0.84) |
| 126146205 p0 | ◽️ | ネモフィラ、セーラー服、創作、オリジナル、オリジナル1000users入り、花と女の子 | flower(0.99), solo(0.98), 1girl(0.97) | flower(1.00), hair_ornament(1.00), solo(0.99) | — |
| 127505237 p0 | 無限の可能性 | オリジナル、クロネコヤマト、創作、オリジナル3000users入り、猫と女の子 | 1girl(1.00), bird(0.97), cat(0.95) | 1girl(0.98), bird(0.93), scarf(0.86) | — |
| 129838384 p0 | 世界が青くなったら | 世界が青くなったら、武田綾乃、装画 | flower(1.00), 1girl(0.99), 1boy(0.99) | flower(0.97), shirt(0.91), short_hair(0.91) | thorns_(arknights)(0.69), seele_vollerei(0.58) |
| 131773449 p0 | 青春翔駆 | ナツノセ、オリジナル、創作、オリジナル1000users入り | 1girl(1.00), skirt(0.96), sky(0.96) | skirt(0.95), cloud(0.91), sky(0.91) | mizuno_ami(0.70), sailor_mercury(0.55) |
| 133551781 p0 | sui | 女の子、オリジナル、創作、オリジナル1000users入り | flower(0.98), solo(0.98), blue_hair(0.97) | solo(0.98), ribbon(0.91), blue_hair(0.91) | — |
| 133949197 p0 | . | パンジー、花、創作、オリジナル、花と女の子、オリジナル3000users入り | flower(1.00), 1girl(0.99), solo(0.98) | 1girl(1.00), solo(0.97), flower(0.97) | furina_(genshin_impact)(0.64) |
| 134932188 p0 | 三分間ミステリー | 装画、オリジナル、創作、オリジナル1000users入り | 1girl(1.00), book(0.98), skirt(0.97) | 1girl(0.99), solo(0.96), skirt(0.96) | — |
| 135789649 p0 | . | オリジナル、創作、オリジナル3000users入り | 1girl(1.00), umbrella(1.00), solo(0.99) | 1girl(1.00), umbrella(0.99), skirt(0.98) | — |
| 135875993 p0 | 祝福 | オリジナル、創作、オリジナル1000users入り、花と女の子 | 1girl(1.00), flower(1.00), solo(0.97) | flower(0.99), solo(0.97), 1girl(0.97) | — |
| 136090720 p0 | ゆれるノンフィクション | オリジナル、創作、オリジナル1000users入り | 1girl(0.99), flower(0.91), skirt(0.91) | 1girl(0.98), solo(0.96), shirt(0.95) | seele_vollerei(0.60) |
| 136135408 p0 | no title | オリジナル、創作、合同展示、オリジナル1000users入り | 1girl(0.98), skirt(0.96), solo(0.95) | 1girl(0.99), solo(0.98), bandaid(0.96) | — |
| 136409747 p0 | Eureka | 花譜、あなた様でしたか、Umbrella、バーチャルYouTuber1000users入り、バーチャルYouTuber | 1girl(0.99), umbrella(0.98), solo(0.96) | solo(0.97), gloves(0.93), 1girl(0.88) | kaf_(kamitsubaki_studio)(0.96), ootori_emu(0.53) |
| 136507284 p0 | Neon | 女の子、オリジナル、創作、オリジナル3000users入り | 1girl(0.97), solo(0.97), black_background(0.97) | solo(0.97), 1girl(0.91), shirt(0.91) | hatsune_miku(0.70) |
| 136651605 p0 | ◆ | オリジナル、創作、オリジナル3000users入り | 1girl(0.99), headphones(0.95), blue_hair(0.94) | solo(0.93), blue_hair(0.87), skirt(0.81) | — |
| 136979056 p0 | ◆ | 制服、オリジナル、創作、花と女の子、オリジナル3000users入り | flower(1.00), 1girl(0.99), solo(0.97) | flower(0.99), solo(0.97), blue_flower(0.95) | — |
| 137165236 p0 | 崩壊 | オリジナル、創作、オリジナル1000users入り | 1girl(0.99), school_desk(0.94), school_uniform(0.92) | short_hair(0.94), 1girl(0.94), solo(0.91) | — |
| 138224031 p0 | 大嫌い | セーラー服、オリジナル、創作、オリジナル1000users入り | 1girl(1.00), flower(0.99), solo(0.98) | solo(0.98), 1girl(0.98), skirt(0.91) | — |
| 140364159 p0 | FAVOY | オリジナル、favoy、創作、水中、オリジナル1000users入り、電車内 | 1girl(1.00), school_uniform(0.98), headphones_around_neck(0.97) | 1girl(1.00), school_uniform(0.98), skirt(0.97) | — |
| 144019439 p0 | 空と散る | デザフェス63、オリジナル、創作、オリジナル1000users入り、花と女の子 | 1girl(0.99), flower(0.98), solo(0.98) | skirt(0.98), solo(0.97), 1girl(0.89) | — |
| 144019439 p1 | 空と散る | デザフェス63、オリジナル、創作、オリジナル1000users入り、花と女の子 | no_humans(1.00), text-only_page(0.99), text_focus(0.95) | white_background(0.76), long_hair(0.71), simple_background(0.70) | hakurei_reimu(0.53), remilia_scarlet(0.53) |
| 148446199 p0 | . | 創作、オリジナル、花と女の子、オリジナル1000users入り、セーラー服 | flower(0.99), 1girl(0.99), solo(0.94) | flower(0.95), school_uniform(0.85), water(0.85) | venti_(genshin_impact)(0.54) |
| 150650618 p0 | サイダー・シンドローム | 創作、オリジナル、オリジナル1000users入り | 1girl(0.99), dress(0.97), socks(0.95) | 1girl(0.94), solo(0.92), bubble(0.85) | — |
| 150912342 p0 | . | 装画 | 1girl(0.99), solo(0.95), shirt(0.93) | 1girl(1.00), shirt(0.97), solo(0.96) | — |
| 151227815 p0 | まだ飛べなくても | 創作、オリジナル、オリジナル1000users入り | 1girl(0.99), socks(0.98), skirt(0.97) | 1girl(0.99), skirt(0.96), solo(0.96) | — |

## Rating signals requiring image inspection

Pixiv source ratings are absent for all 37 pages, and no R-18/R-18G source Tags were found. However, Camie v2's top rating class is not rating_general on these six pages. These are model flags only, not a content-rating decision:

| Page | Camie top class | General | Sensitive | Questionable | Explicit |
|---|---|---:|---:|---:|---:|
| 110024346 p0 | rating_sensitive | 0.650 | 0.695 | 0.164 | 0.089 |
| 131773449 p0 | rating_sensitive | 0.610 | 0.727 | 0.097 | 0.076 |
| 136090720 p0 | rating_sensitive | 0.530 | 0.792 | 0.358 | 0.188 |
| 136651605 p0 | rating_sensitive | 0.609 | 0.720 | 0.299 | 0.147 |
| 144019439 p1 | rating_sensitive | 0.655 | 0.658 | 0.352 | 0.360 |
| 150650618 p0 | rating_sensitive | 0.421 | 0.922 | 0.269 | 0.120 |

Camie rating_sensitive is >=0.35 on all 37 pages (range 0.356–0.922; median 0.574), while rating_general can also be high on the same page. These are independent, non-normalized model scores, not mutually exclusive class probabilities or a defensible automatic exclusion threshold. Camie has rating_questionable >=0.30 or rating_explicit >=0.30 on 136090720 p0 and 144019439 p1. Inspect all pages visually, prioritizing these two and the six top-class mismatches, before deciding ordinary-batch eligibility. Neither model scores nor missing Pixiv source ratings certify visual eligibility. Do not classify as R-18/R-18G without image evidence.

## Character and copyright candidates

The table above identifies 13 pages with Camie character candidates >=0.50. Camie also emits a non-original top copyright candidate >=0.60 on 17 pages. These are review prompts, not confirmed character/franchise labels. The original image, Pixiv tags, title and commission context must be reconciled. A vocabulary hit or high model score is not evidence that a depicted character is present.

## Offline vocabulary audit

All 1,340 unique tag-like strings from both models' category outputs and extra-candidate pools were resolved locally against the fixed snapshot:

| Match state | Count |
|---|---:|
| exact | 1,303 |
| active alias | 7 |
| deprecated unmapped | 16 |
| unmatched | 14 |
| ambiguous/error | 0 |

These are lexical lookup outcomes only. They do not promote candidates into final labels. Model categories such as artist/year/meta are not automatically image tags. Wiki page coverage in this public snapshot is zero.

## Source-context handling

Pixiv Titles, Captions and Tags were retained from original JSON. Many Captions are promotional context for exhibitions, music videos, jacket illustrations, book covers and commercial collaborations. They may help identify provenance, but they do not describe every visible element on a particular page. Work-level Tags and Captions must not be mechanically copied as page-level visual facts.

## Resume instructions

1. Resume existing FIFO ticket r-round01-08-hagi-7; do not enqueue a duplicate.
2. When this ticket is the active request, create the immutable retrieval-request file exactly once and use its commit SHA to locate the real Action run.
3. Verify Artifact CRC, each volume SHA-256, reconstructed archive SHA-256, ZIP CRC, exact Manifest paths and every extracted image SHA-256.
4. Retrieve remaining two Packages sequentially under FIFO after checking shared cache.
5. Inspect every actual image, prioritizing rating-flagged pages and character/copyright candidate disagreements. Only then create V1.2 English Danbooru tags, explicit characters mapping, English/Chinese Captions and Chinese search tags. Submit full audit and sample pages; do not mark completed.
