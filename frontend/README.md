# Packaged syntax highlighting

The Python panel ships the generated `panel_assets/syntax.js` and its Prism MIT license. Running or installing REBeCA does not require Node, npm or a CDN.

To change grammars or rebuild the asset:

```sh
cd frontend
npm ci --ignore-scripts
npm run build
```

Commit `package-lock.json`, the readable `syntax.js` entry point, and the generated bundle/license together. Dependencies are pinned; the build includes only Prism core plus Python, YAML, TOML and JSON grammars. Unknown extensions use plain text. The adapter converts tokens into text nodes/spans rather than interpreting source as HTML. Large files fall back to the native plain-text editor.

The colored layer is hidden from accessibility APIs; the native textarea remains the single editable/copyable source. It retains selection, IME, undo, indentation, save shortcuts, read-only state and resize behavior. Both layers use identical typography and synchronized scrolling. Forced-colors mode uses the native editor.

The project Code workspace adds a dark token palette, a synchronized line-number gutter and file navigation through packaged `code.css`/`code.js`. It reuses this bundle and the native textarea; changing the workspace layout or palette does not require rebuilding Prism.
