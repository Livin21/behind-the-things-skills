# Traps (every one has happened)

| # | Symptom | Cause | Fix |
|---|---|---|---|
| 1 | Text "occluded" by `#wipe` mid-scene; the panel sits over the frame | A CSS `transform` plus GSAP `yPercent`/`x`/`scale` on the same element are **summed** | Never give a tweened element a CSS transform. Use `gsap.set`, or centre it with a wrapper (flex) |
| 2 | StaticGuard: "Font families used without @font-face" | Font named in CSS only | Local `@font-face` plus woff2 in `assets/fonts/` |
| 3 | Objects slide under the captions late in a long scene | Push-in growth | Keep the 7% cap; lay out inside x 104–912, y 258–1211 before the push |
| 4 | An SVG part scales or rotates from its corner | GSAP's default origin for SVG is the top-left | `transformOrigin: "50% 50%"` in the tween |
| 5 | Items peek in at the frame edge before they should | The `from` offset is too small | The start state must be fully off canvas; snapshot each scene's first frame |
| 6 | Labels wrap inside fixed-width boxes | Box narrower than the label | `white-space: nowrap`; size the box to the longest label |
| 7 | A tag beside a centred object runs past x 940 | 32 px Azeret Mono with tracking ≈ 22.4 px per character, plus 40–48 px padding (measured on L02, L04 and 018, 16 Nov) | Measure; put the tag above or below, or run the leader down to it |
| 8 | A moving dot or packet covers labels | A shared lane | Give the mover its own lane beside the labels |
| 9 | Blank default cover on the platforms | The hook object fades in | No opacity entrance on the hook; check `frame0.png` from the render. A t = 0.3 snapshot won't catch it |
| 10 | `content_overlap` on a stamp over text, or on stacked swap tags | An intentional overlap | `data-layout-allow-overlap` on both elements |
| 11 | Type-floor warning on tiny text | Decorative text, or normal text inside something later scaled down (a shrunken casing) | `data-layout-ignore` on it |
| 12 | A fake barcode or QR code | Drawn by eye | Generate it from the spec in code; decode-test a rendered frame (for example with jsQR) |
| 13 | A missing glyph (□) in a tag | The font lacks `°`, `–`, `→`, `−`, `≈`, `×`, `’` or `✓` (035, 052) | Check the glyphs in the font; use words ("600 DEGREES C") or draw arrows as SVG |
| 14 | "Inactive" icon parts are invisible | Shade-coloured fills on the paper background | Give inactive parts an ink-2 outline |
| 15 | SVG `<text>` in the wrong font | `.tag` styles don't reach into SVG | Give SVG text its own font class |
| 16 | Contrast or type check flags a counter or readout | `check` measures text at whatever value it holds at the sample time | Expected; confirm the final value visually |
| 17 | A drawing jumps to the top-left when tweened | GSAP `x`/`y`/`scale` on an SVG `<g>` that has `transform="translate(...)"` replaces that translate | Tween an outer wrapper with no transform attribute; the inner group keeps the placement |
| 18 | `check` warns `gsap_repeated_fromto_without_baseline` | Repeated `fromTo` pulses on one element (a button pressed several times) each render their start state immediately | Add `immediateRender: false` to every pulse after the first |
| 19 | A line drawn on with `strokeDashoffset` shows a dot, or a 1 px sliver on frame 0, before it draws | Dash, gap and offset all equal to the length L leave the round cap visible | Use L + 4 for the dash, the gap and the offset (052, 058) |
| 20 | A `clip-path` on an SVG group clips the wrong area | On a group with a `transform`, the clip is read in that group's own coordinates | Put the clip on a wrapper `<g>` with no transform (049) |
| 21 | Text hidden under the wipe and "nothing changes" warnings, but no script error in `check` | A page function named `top` clashes with `window.top`, so the script fails to load; the error is only in `check`'s JSON report | Give page functions names that aren't window properties (`top`, `name`, `parent`, `status`) (050) |
| 22 | `check` prints "Check failed" with "0 errors" | The real cause is at the top of the output, for example a StaticGuard clash between `gsap.set` opacity 0 and `gsap.from` opacity 0 on one element | Read the output from the top; give each element one starting opacity (052) |
| 23 | A right-pointing callout (`.callout.h.rev`, tag on the left) sits off its anchor | It is placed with `right:`, not `left:` | `right: W − (anchor x + 7)`, where W is the containing box's width (1080 on the stage) and 7 is half the dot (061) |
| 24 | A render shows an older version of the edit | A queued render reads `index.html` when it starts, not when it's submitted | Finish editing before you submit; to change a waiting render, stop your own and submit again (056) |
| 25 | A render waits 20 minutes or more | HyperFrames renders one job at a time per account, and a long-form render holds the queue (063) | Wait, and never stop another agent's render; batch fixes into one re-render |
