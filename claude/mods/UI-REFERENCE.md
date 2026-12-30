# Mod UI notes

Traps and recipes for drawing in a Claude Code mod, checked against version 2.1.358. They cover what is easy to miss. For the full list of props, events and limits, load the `plugin-authoring` skill, or search `.claude-plugin/types/claude-code/index.d.ts`, which Claude Code writes into a mod's folder when it loads the mod. Where these notes and the types disagree, the types are right.

**Keep this file current.** Claude Code and Claude.app change what a mod can draw. When `claude --version` is newer than the version above, or Claude.app draws something differently, check the notes you rely on against the new types. Correct what changed, and update the version once you have checked the whole file.

## Styling

There is no stylesheet, `className` or `style` prop. An element takes only the props in its type, and one unknown prop makes Claude Code skip the whole hook. That includes CSS habits such as `opacity`, `zIndex`, `maxWidth`, `borderRadius` and `display="grid"`.

Real CSS works only in a `<style>` inside an `Svg`. `$.theme.set({ style })` restyles the messages in the desktop app, and does not reach a pane.

- **Spacing:** a number is character cells everywhere. The steps `xs` to `xl` differ between surfaces, so use numbers when the layout has to match.
- **Width:** `Box` takes cells or a percentage of its parent, such as `"48%"`.
- **Color:** use a theme key such as `error` or `inactive`, so that the color follows the person's theme. Palette names such as `surface-0` are for themes, and a `Box` does not know them.

## Surfaces

`Box`, `Text`, `Button`, `Input`, `Select`, `Link`, `Code`, `Markdown` and `Progress` are in every surface's table. The rest differ:

| | terminal | desktop | mobile | vscode |
|---|---|---|---|---|
| `Svg` | no | yes | yes | yes |
| `Client` | yes | yes | no | no |
| `Raster` | yes | no | no | no |
| `Image` | in some terminals, else its `alt` | yes | its `alt` | its `alt` |
| `Shader` (backdrop only) | no | yes | yes | no |

- **Terminal:** ignores `size`, so do not show importance by size alone.
- **Terminal and VS Code:** cannot scroll sideways. `overflowX="scroll"` cuts each line at the edge.
- **Desktop and VS Code:** always cut a long line at its end, even with `truncate-start` or `truncate-middle`.
- **Mobile:** wraps a cut line unless `maxLines` is set. An app that does not support `Input` or `Select` shows nothing in its place, and the hook cannot tell.

## Panes

- **Opening:** a pane that the person asked for opens at any width. One that the mod opens by itself stays undrawn on a terminal under 144 columns, or 110 if the person asked for it before. Check `isPlaced` in the result.
- **Size:** `rows`, `columns`, `placement` and `focus` are requests. Lay out to `e.props.bodyColumns`, because a docked pane is narrower than `e.viewport.columns`. A change of height alone does not redraw.
- **Seat:** `e.props.placement` is `dock`, `inline`, `widget` or `full`. In a `widget`, draw what reads at a glance, because clicks may not reach it.
- **State:** keep values in `$.state`, because module variables are lost on reload. Reading one while drawing makes the pane redraw when it changes. Writing while drawing is denied, so write from `onPress` or another event, with `update($, atom, fn)`.
- **Lists:** give each `Button` its own `key`, or a redraw can mix them up.

## Recipes

A grid of cards, with the number of columns taken from the pane's width. The percentages leave room for the gaps:

```tsx
const cols = e.props.bodyColumns >= 120 ? 3 : e.props.bodyColumns >= 70 ? 2 : 1
const width = { 1: '100%', 2: '48%', 3: '31%' }[cols]

<Box flexWrap="wrap" columnGap={1} rowGap={1}>
  {items.map(item => (
    <Box key={item.id} width={width} flexDirection="column" borderStyle="round" paddingX={1}>
      <Text wrap="truncate-end" maxLines={1}>{item.title}</Text>
    </Box>
  ))}
</Box>
```

| Need | Use |
|---|---|
| Table | `Box overflowX="scroll"` around one `Text mono` per row |
| Collapsible section | A `Button` as the heading and a `$.state` value. Draw the children only when it is open. |
| Badge | `Text inverse` with a space on each side |
| Divider | A `Text` of `─` repeated `bodyColumns` times |
| Tooltip | A `Box` with a `key`, holding a `Box position="absolute" display="none" hover={{ display: 'flex' }}` |
| Progress of a task | `Progress` |
| Level, such as usage | A colored `Box` with a percentage `width`, inside a `Box` with a `backgroundColor` |
| Chart | `Svg`, and `Raster` on the terminal |
