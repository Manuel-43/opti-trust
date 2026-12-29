# Imaging protocol

## Equipment (roughly $80–170)

| Item | Notes |
|---|---|
| Camera | Phone with a clip-on macro lens, or a USB microscope (about 200x) |
| Manual camera app | Must lock focus, exposure (ISO and shutter), and white balance. Save RAW if possible |
| Stand | Rigid. Same height and angle every time |
| Placement jig | A card with a cut-out or two corner stops, so every chip sits in the same spot, pin 1 top-left |
| Gray card | An 18% photographer's gray card, for calibrating light levels each session |
| Diffuse white light | LED ring light or a lightbox |
| Linear polarizer film | One sheet over the light, one over the lens |
| Small LED flashlight | For raking light, fixed in a clamp at 10–15° |
| 365 nm UV flashlight | Must be true 365 nm, not 395 nm |
| UV-blocking glasses (UV400) | For you and anyone else in the room |
| Wet sandpaper (400–800 grit), matte black paint marker, white paint pen | For making positive controls |
| Nitrile gloves, dust mask | For sanding and painting |

## The three groups of parts

Pick **one part number** in one package type, sold both by authorized distributors and on marketplaces (for example a popular microcontroller or op-amp).

| Folder | How many | What | Used for |
|---|---|---|---|
| `authorized/` | 20 | Bought from an authorized distributor (Digi-Key, Mouser, Arrow) | Known clean parts |
| `tampered/` | 10 | **More** authorized parts that you deliberately tamper with yourself | Known "fakes": the positive controls |
| `unverified/` | 20 | From several marketplace sellers | Scored only. Not used to measure accuracy, because their truth is unknown |

Record for each part: group, seller, price, date code, lot code, date bought, and (for tampered parts) exactly what you did. Store this in `data/parts.csv`.

### Making positive controls

Photograph each part **before** tampering too, and keep those photos in `authorized/` under a different id. Then split the 10:

- **Sanded (about 3):** wet-sand the top lightly in one direction until the marking fades, as remarkers do.
- **Re-coated, "blacktopped" (about 3):** cover the top with a thin layer of matte black paint marker. Let it dry fully.
- **Sanded, re-coated and re-marked (about 4):** sand, re-coat, then write a fake marking with a white paint pen.

Honest limitation: home-made tampering is probably cruder than professional counterfeiting, so accuracy measured on these controls is likely higher than real-world accuracy. State this in every write-up.

## Each session: calibrate first

1. Fix the camera in the stand and the chip jig on the table. Don't move them during the session.
2. Lock focus, ISO, shutter speed and white balance. Turn off HDR, night mode, "scene optimizer" and beauty filters.
3. Put the gray card where the chip goes and take one photo per lighting mode. Save them in `data/sessions/<session id>/` as `brightfield.jpg`, `raking.jpg`, `crosspol.jpg` and `uv.jpg`. Use the date as the session id, for example `2027-01-09`.
4. Photograph the parts. In each part folder, add a `session.txt` file containing the session id. The analysis then scales every photo so the gray card reads the same in every session.

## Capture routine (per part)

Place the part in the jig with pin 1 at top-left.

1. **brightfield:** diffuse light, no polarizers.
2. **raking:** room dark, flashlight in its clamp at 10–15°, always from the same side.
3. **crosspol:** polarizer on the light, second polarizer on the lens, rotated until glare disappears. Mark the angle so you can repeat it.
4. **uv:** room dark, glasses on, UV light only.

Save as `data/<group>/<part_id>/brightfield.jpg`, `raking.jpg`, `crosspol.jpg`, `uv.jpg`, plus `session.txt`.

## Repeatability check

On a different day, re-shoot 3 authorized and 2 tampered parts after a fresh calibration. Save each shoot as `data/repeat/<part_id>/<shoot>/` (with its own `session.txt`). The analysis reports how much each part's score moved and whether any verdict flipped. If verdicts flip, fix the setup before collecting more data.

## Choosing the threshold

`python -m optitrust.analyze data/ --max-miss 0.05` picks the highest suspect-score threshold that still catches at least 95% of known-tampered parts, then reports the false-alarm rate it costs, with 95% confidence intervals. With only 10 tampered parts, those intervals will be wide. Say so, and publish the list of failures the analysis prints.

## Safety

- **UV (365 nm):** UV-blocking glasses for everyone in the room. Never look into the lamp or point it at anyone. Keep skin exposure short, and don't hold the beam on your hand. Keep it away from children and pets.
- **Sanding:** chip packaging contains glass/silica filler. Sand wet, wear a dust mask and gloves, work over paper you throw away, and wash your hands after.
- **Paint markers:** use them with ventilation.
- **Parts:** bag and label every unverified and tampered part. Never resell or use them.
