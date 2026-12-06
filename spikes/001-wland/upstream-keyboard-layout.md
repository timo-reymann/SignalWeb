<!--
Draft issue for https://github.com/pithings/wland — proposed for filing
under Timo's GitHub account. Not sent yet.
-->

# Configurable keyboard layout (keymap) — currently fixed to US

## What happens

The compositor ships a single, hardcoded US keymap. Typing on a
non-US-physical keyboard (e.g. German QWERTZ) in a browser produces the US
character at each physical position: z and y swap, `ü` arrives as `[`,
`ß` as `-`, and ö/ä are unreachable. The README already lists this under
known limits ("The keyboard layout is fixed to US").

## Why it's mechanical, not fundamental

Input already does the right thing: browser `keydown` handlers map
`event.code` (the **physical** key position) to evdev keycodes and send
those — that model is exactly what makes arbitrary layouts possible, since
any xkb keymap can interpret a physical keycode. The layout itself lives in
the keymap text the engine composes and hands to the relay as a memfd
(`wl_keyboard.keymap`, aux = keymap text, browser→server per STREAM.md).
Only that one hardcoded string would need to vary.

## Proposal

A `layout` option on the engine (and therefore on `createWland` /
`createHeadless` / the relay page), e.g.:

```js
createWland({ container, layout: "de" })   // default "us"
```

Two implementation shapes, both self-contained in the browser side (no
relay/protocol change, since the keymap travels as text):

1. Embed precompiled keymap texts for a handful of layouts (us, de, fr,
   gb, …) — a few KB each, no new dependency.
2. Compile keymaps at runtime with libxkbcommon compiled to wasm — flexible,
   slightly heavier.

With a German keymap, dead keys and compose sequences then work too, since
the app's own xkb stack does the character work.

## Why it matters here

We're evaluating wland as the display backend for a self-hosted Signal Web
UI (SignalWeb), and the users are German — umlauts are a hard requirement
for a chat app. Everything else about the setup works (Electron app as a
native Wayland client, rendering, session persistence, input path); this is
the one blocking gap for us. Happy to test a branch or help with a PR.
