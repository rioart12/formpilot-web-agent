# PCA UI Design Kit — Execution Observatory

This kit is a compact starting point for redesigning the Personal Cognitive Agent UI.

## Direction

The recommended product pattern is **Execution Observatory**:
- command-first entry
- automatically generated execution map
- visible real-world verification
- memory and system context alongside execution
- desktop-native, technical, dark, dense but readable

Do not turn PCA into a workflow editor.

## Included

- `styles/pca-tokens.css` — starter dark technical design tokens
- `assets/icons/*.svg` — lightweight local starter icons
- `reference-links/REFERENCES.md` — researched visual references and source links
- `PCA_REDESIGN_PROMPT.md` — implementation prompt for Antigravity/Gemini

## Recommended external packages

For a React frontend, prefer the official Microsoft Fluent UI System Icons:

```bash
npm install @fluentui/react-icons
```

Or for plain SVG assets:

```bash
npm install @fluentui/svg-icons
```

Source: https://github.com/microsoft/fluentui-system-icons

For Radix color scales when you need accessible dark-mode semantic scales:

```bash
npm install @radix-ui/colors
```

Source: https://www.radix-ui.com/colors

## Important

The third-party screenshots in `REFERENCES.md` are visual references, not production assets. The production UI should use original components and licensed/open-source icon assets.
