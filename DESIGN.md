# Design

Tokens live in `frontend/app/globals.css`; components in `frontend/components/ui.tsx`.

- **Tone:** a calm working tool. Hierarchy comes from type and space before borders.
- **Color:** green-tinted neutrals with one pine accent (`accent`). `warn` and `danger` are for status only. Light and dark follow the system setting.
- **Type:** Geist. 14px (`text-sm`) is the smallest size. Prose is capped at `max-w-prose`.
- **Spacing:** Tailwind's 4px scale, without arbitrary values.
- **Radius:** 4px tags, 8px controls, 12px panels.
- **Surfaces:** one level only. Never nest bordered boxes.
- **Icons:** Lucide, 16px inline and 20px for standalone controls.
- **Status:** always icon, label and color together.
- **Targets:** interactive elements are at least 44px tall.
