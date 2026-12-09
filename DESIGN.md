# Design

Mood: an Apple-Maps-style tool for flat hunting. Big photos first, the numbers that decide on frosted glass right next to them, and small moments of joy when something is saved. Glass is used for one purpose only: to keep controls and facts readable on top of photos and the map.

## Color (OKLCH, restrained)

Surfaces stay neutral; warmth lives in the honey accent and the photos. Light and dark follow the system setting.

| Role | Light | Dark | Use |
|---|---|---|---|
| `--bg` | `oklch(0.955 0.003 68)` | `oklch(0.13 0.003 68)` | phone background behind cards |
| `--card` | `oklch(1 0 0)` | `oklch(0.205 0.005 68)` | listing cards, swipe card |
| `--card-quiet` | `oklch(0.925 0.005 68)` | `oklch(0.26 0.006 68)` | pills, buttons, cost table |
| `--glass` / `--glass-strong` | white at 62 % / 82 % | near-black at 60 % / 82 % | floating panel, tab bar / sheets and pills on photos |
| `--ink` | `oklch(0.2 0.012 68)` | `oklch(0.96 0.004 68)` | primary text, numbers |
| `--ink-2` | `oklch(0.45 0.012 68)` | `oklch(0.76 0.01 68)` | secondary text |
| `--honey` | `oklch(0.74 0.162 68)` | `oklch(0.78 0.155 70)` | "Neu", office pin, active toggles, focus ring |
| `--fav` | `oklch(0.6 0.21 18)` | `oklch(0.7 0.19 18)` | heart, heart burst |
| `--good` | `oklch(0.52 0.13 150)` | `oklch(0.8 0.14 150)` | warm rent within the target |

Glass = `backdrop-filter: blur(26px) saturate(180%)` plus a 1 px inner highlight edge. HWB classes use the EU energy-label scale as a letter badge; the letter always carries the meaning.

## Typography

System UI stack so the home-screen app feels native. Prices use rounded numerals (`ui-rounded`, SF Pro Rounded) with tabular figures. Scale 12 · 13 · 15 · 16 · 20 · 26 px; title 750 weight, prices 750, labels 600–650.

## Layout

- Desktop (≥ 900 px): the map fills the window. The list floats on the left as a glass panel (440 px, 12 px inset, 30 px radius) with a sticky header (title, sync, Liste/Durchgehen switch, collections, filter). Map fitting and selection keep pins out from under the panel.
- Phone: full-screen list or swipe deck, floating pill-shaped glass tab bar (Durchgehen · Liste · Karte) above the home indicator. Map is full-bleed.
- Spacing 4 · 8 · 12 · 16 · 24 · 32. Radius 10 / 14 / 22 / 30 px.

## Components

- Listing card: 16:10 photo strip, swiped horizontally through all pictures (counter "3 / 12"); floor plans come last, shown uncropped on white, with a "Grundriss" button that jumps to them. Tapping a photo opens the full-screen viewer. On the photo a glass price pill (warm rent + €/m²), "Neu"/"offline" badges top left, and a glass capsule with ✕ · Später · ♥ top right. Below: rooms · m² · place, distance to office, heating · HWB · Erstkosten, present features as honey chips, "Details" to expand costs, description and portal links.
- Swipe card: tap the left or right third of the photo to step through pictures (story-style progress bars on top), tap the middle for the full-screen viewer, "Grundriss" chip jumps to the plan. Full-bleed photo with a blurred copy of it as the ambient background. A glass sheet at the bottom shows the same facts as the list card; "Details" expands it in place and scrolls. Round glass buttons: undo · ✕ · Später · ♥.
- Feature chips: yes = honey with check; in details, unknown = muted "?", no = struck through. Never colour only.
- Map pins: rounded price pills; new = honey ring and dot, favourite = red heart, selected = ink. Clusters are ink discs with a honey ring if they contain something new. Office = honey pill.

- Viewer: black full-screen dialog, scroll-snap paging, counter, "Grundriss" jump, arrow buttons on pointer devices, arrow keys.

## Motion

Snappy: expo-out (`cubic-bezier(0.16, 1, 0.3, 1)`), 120–180 ms for presses and controls, 200–300 ms for cards. Nothing waits on an animation longer than that.

- Buttons scale down on press; the heart pops when filled.
- List cards swipe sideways (right = merken, left = kein Interesse). A red or ink action surface is revealed behind them, and it brightens once the card passes the commit distance. Released short, the card springs back.
- Decided cards fly out in their direction, then the gap collapses.
- Swipe deck: the card follows the finger and rotates up to 8°. The next card grows into place as you drag, and the matching round button swells and fills when the decision is armed. Undo flies the card back in from where it left.
- On a collection or sort change, list cards rise in a short stagger (30 ms steps, first 8 only).
- Tabs cross-fade via view transitions (180 ms).
- Saving sends a short burst of hearts from the button or photo. Reduced motion: no rotation, fly-out or burst; transitions become instant.
