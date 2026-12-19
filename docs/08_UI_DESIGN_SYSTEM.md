# 08 · UI Design System — "Academic, not generated"

## 1. Design intent
POORNA should feel like the **portal of a respected engineering college**, closer to a well-designed university records system or an annual academic report than a startup SaaS landing page. Calm, trustworthy, information-dense, document-like. Faculty should feel they are working with their own academic records.

Keywords: *ledger, register, gazette, prospectus, marksheet.*

## 2. Anti-"AI look" rules (must follow)
**Never use:**
- Purple/indigo/blue-violet gradients, neon glows, mesh backgrounds, glassmorphism/blur cards.
- Emoji as icons or bullets; sparkle ✨ icons for AI.
- Hero sections with big gradient headline + three identical feature cards.
- Over-rounded everything (rounded-2xl/3xl), heavy drop shadows, floating pill buttons everywhere.
- Generic "Welcome back 👋" greetings, Lorem ipsum, "Acme Inc", stock dashboards with random sparkline tiles.
- Identical card grids as the default layout for every page.
- Inter/Poppins as the only font, centered everything, gradient text.
- Fake-looking metrics. Every number shown must come from the database.

**Do:**
- Use **tables, ruled lists, definition lists and matrices** as primary layout; cards only when the object is genuinely card-like (a subject, a report).
- Tight vertical rhythm, left-aligned text, strong typographic hierarchy, thin 1px rules, subtle paper-like surfaces.
- Real institutional vocabulary and realistic content (see §8).
- Restrained colour: neutral paper background, one deep institutional accent, semantic status colours used sparingly.
- Small, purposeful details: running headers, section numbering ("2.1"), table captions, footnotes, a footer line with academic year and version.
- Square-ish corners (4–6px max), borders rather than shadows.

## 3. Colour tokens (`tokens.css` + Tailwind theme)
Light theme only (no dark mode, one theme polished well).

| Token | Hex | Use |
|---|---|---|
| `--paper` | `#FAF8F3` | App background (warm off-white) |
| `--surface` | `#FFFFFF` | Tables, panels |
| `--ink` | `#1B1F2A` | Primary text |
| `--ink-soft` | `#4A5160` | Secondary text |
| `--ink-faint` | `#7B8190` | Captions, placeholders |
| `--rule` | `#DDD7CA` | Borders, dividers |
| `--rule-strong` | `#B9B09C` | Table headers underline, focus |
| `--navy` | `#17253F` | Primary accent, sidebar, headings |
| `--maroon` | `#7B1E2B` | Secondary accent (institution mark, key actions) |
| `--gold` | `#A8801F` | Sparse highlights (current academic year chip) |
| `--ok` | `#2F6B4F` | Target met |
| `--warn` | `#B26A00` | Moderate / needs attention |
| `--bad` | `#A12A2A` | Weak / critical / errors |
| `--info` | `#2C5C8A` | Neutral notice |

Role accents (used only as a thin top bar and role badge, never as large fills):
Super Admin = navy `#17253F`, HoD = teal-green `#1F5F5B`, Teacher = maroon `#7B1E2B`. Matches workflow lanes in spirit but toned down.

Attainment level scale (consistent everywhere): Level 0 `#A12A2A` · Level 1 `#D08A2E` · Level 2 `#7FA05A` · Level 3 `#2F6B4F`. Provide a colour-blind-safe pattern/label (number inside the cell is always shown).

## 4. Typography
- **Headings:** `Source Serif 4` (600/700). Page titles 28px, section titles 20px, with tight letter-spacing.
- **UI/body:** `IBM Plex Sans` (400/500/600), 14px base, 13px in dense tables.
- **Numbers/tables/codes:** `IBM Plex Mono` or tabular-nums feature for CO/PO codes, marks, roll numbers.
- Load via `@fontsource` packages (offline-safe; no Google Fonts CDN at demo time).
- Line-height 1.5 body, 1.25 headings. Max line length 72ch for prose.
- Uppercase small labels (`11px`, letter-spacing `0.06em`, `--ink-faint`) for table column headers and field labels.

## 5. Layout
- **App shell:** left sidebar 248px, navy, with institution crest placeholder (monogram, not a logo-generator look) and institution name in serif; role badge under name; nav groups with small uppercase group labels. No collapsing animation needed.
- **Top bar (56px):** breadcrumb on left (always accurate, each crumb clickable), academic year chip (read-only, shows current year), user menu on right (Profile, Change password, Sign out). No notification bell, no search box unless search is built.
- **Page header:** serif title, one-line description in `--ink-soft`, primary action on right (one primary per page).
- **Content width:** fluid up to 1280px; data-dense pages (mapping matrix, marks) may use full width with horizontal scroll inside the table container.
- **Footer line on every authenticated page:** `Academic Year 2026-27 · POORNA v1.0 · AI suggests. Faculty approves. Every approval and assignment is logged.`
- Login screen: split layout, left navy panel with institution name and one calm line about outcome-based education (no illustrations), right a plain form. Subtle ruled-paper pattern allowed (CSS lines at 3% opacity).

## 6. Components (build once, reuse)
| Component | Notes |
|---|---|
| `Button` | variants: primary (navy), secondary (outline), danger (bad), text. 36px height, 4px radius. Loading state built in. |
| `DataTable` | TanStack Table; sticky header, zebra off (use hairlines), sortable headers, row hover `#F4F1EA`, empty state with a real next action |
| `StatusBadge` | Small, square-ish, text + colour (Pending, Approved, Returned, Weak, Met…) |
| `LevelCell` | Colour-coded 0–3 value with numeric label |
| `MappingMatrix` | CO × PO/PSO grid; click a cell to cycle 0→1→2→3 (workbench) or read-only mode; legend; column totals |
| `ConfidenceChip` | High/Review/Low with numeric percentage |
| `SourceBadge` | "Gemini live" / "Cached response" / "Sample response (offline)" |
| `ReviewRow` | AI suggestion with Approve / Edit / Reject actions |
| `Stepper` | Teacher subject workflow checklist, each step links to its tab |
| `InviteLinkBox` | Shows link, Copy button (copied toast), expiry, status |
| `FileDropzone` | Accepts allowed types, shows template download link, parse summary, error table |
| `Drawer` | "How was this calculated?" trace; audit entry detail |
| `ConfirmDialog` | For approve/return/revoke/deactivate actions |
| `Toast` | Success/error; short, no emoji |
| `EmptyState` | Plain text + one real action button (never a dead end) |
| `Charts` | Recharts wrappers with unified palette (below) |
| `AuditTimeline` | Ruled list: time, actor (role), action, entity |

## 7. Charts
- Radar for PO/PSO attainment with a dashed target ring at 2.0.
- Horizontal bar for CO attainment with target line; bars coloured by level scale.
- Grouped bar for before/after interventions and cycle-over-cycle.
- Stacked bar for assessment coverage per CO and Bloom distribution.
- Use muted navy, teal-green, maroon, sand `#C9B88F`, slate `#6B7A90`. No gradients under bars, no glow, thin gridlines, axis labels in IBM Plex Sans 12px, values labelled directly where space allows.
- Every chart has a caption line (e.g. "Figure 2. CO attainment against target level 2.0") and a **"View data table"** toggle that works (accessibility and traceability).

## 8. Content and vocabulary
Use: *Academic Year, Semester, Division, Programme, Course Code, Credits, Head of Department, Faculty, Course Outcome, Program Outcome, Attainment, Level, Direct / Indirect, In-Sem, End-Sem, Roll No., Remedial Session, Accreditation.*
Fictional institution used in seed data: **"Pune Institute of Computer Technology (PICT), Pune"** (clearly synthetic). Monogram "PICT" in a maroon circle in the sidebar header. Use Pune Institute of Computer Technology (PICT) as the institution name (per DECISIONS.md D14); keep all faculty/student/marks data synthetic.
Microcopy: factual and short. Examples: "3 reports awaiting your approval", "No subjects assigned yet. Your Head of Department will assign subjects to you." Avoid exclamation marks.
Dates: `19 Dec 2026`. Numbers: Indian digit grouping where relevant, attainment with 2 decimals.

## 9. States every screen must handle
Loading (skeleton rows or a thin top progress bar), empty (explanatory text + real action), error (message + Retry button that actually refetches), forbidden (clear message + link to the user's home), validation errors inline under fields.

## 10. Accessibility and quality bar
- WCAG AA contrast, visible focus rings (2px `--navy` with offset), keyboard operable dialogs/tables/matrix, labels on all inputs, `aria-live` for toasts.
- Responsive down to 1024px (primary); tablet 768px should be usable; mobile layouts are not a priority, but nothing should overflow the viewport.
- Print stylesheet for report preview pages (paper look is a feature).
- No layout shift on data load.

## 11. "No dead ends" rule (UI contract)
A reviewer should be able to click **every** visible control and land on a working screen or see a real action complete. Specifically:
- No `href="#"`, no empty handlers, no disabled placeholder buttons, no "Coming soon", no tabs without content.
- If a feature is not built, **remove it from the UI**.
- Every table row action, breadcrumb, card and KPI tile either navigates somewhere meaningful (the filtered list behind that number) or is not interactive (and then must not look interactive).
- Add a Playwright "crawler" test (see `12_BUILD_PLAN.md`) that visits every route in `09_SCREENS_AND_NAVIGATION.md` per role, clicks every link/button on safe screens, and fails on 404, console errors, or no-op clicks.
