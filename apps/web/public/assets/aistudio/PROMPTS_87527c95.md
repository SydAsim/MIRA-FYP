# MIRA Dashboard Prompts

Use these in order. Upload your 5 reference images with Prompt 1.

## Prompt 1: Extract the system (no building yet)
```
Read the attached SKILL.md first. Then analyze my 5 reference images and
write a design token spec for the MIRA dashboard: grid, shell and radius
rules, card anatomy, type scale, spacing rhythm, color roles, border and
shadow treatment, chart style, hatch-pattern usage, density.
Do not copy any single reference. Tell me what you kept from SKILL.md,
what you changed after looking at the images, and why.
Output the spec as CSS variables plus a short table. Do not write any
screen code yet.
```

## Prompt 2: Build the Overview screen
```
Using the approved tokens, build the MIRA Overview screen in
Next.js + Tailwind + shadcn/ui, with shadcn charts for graphs.
Use the real data from SKILL.md, including the failed call, the
recovered booking, and one long Urdu name.
The Verification Trace is the memorable element and the largest card.
Hatch = pending, solid = verified.
Before coding, show a plan: ASCII wireframe, tokens, and what you
changed after checking it against the anti-slop rules.
Build this one screen only.
```

## Prompt 3: Critique loop (attach a screenshot)
```
Act as a senior product designer at an agency. List the 10 weakest
points of this screen, ordered by impact: hierarchy, spacing
consistency, chart styling, copy, density, accessibility.
Do not fix anything yet. Then wait for me to pick which to fix.
```

## Prompt 4: Call detail screen
```
Reuse the same tokens and components. Build the Call detail screen:
bilingual transcript (Urdu RTL with Noto Nastaliq Urdu, English LTR),
the state-machine trace (Plan, Observe, Execute, Verify, Recover,
Complete), and a panel showing the post-condition query and its result.
One failed-then-recovered call as the example data.
```

## Prompt 5: Evaluation screen (thesis)
```
Build the Evaluation screen: MIRA with verification vs native
tool-calling baseline. Show false-confirmation rate per run, total runs,
and a plain-language result summary. Same tokens, no new colors.
```

## Setup commands (verify against current docs)
```
npx create-next-app@latest mira-dashboard --ts --tailwind --app
cd mira-dashboard
npx shadcn@latest init
npx shadcn@latest add card button table tabs sheet dialog command badge tooltip sidebar popover calendar chart
npm i @tanstack/react-table motion lucide-react @livekit/components-react
```

## If you use Claude Code
Put the folder at `.claude/skills/mira-dashboard-design/` in your repo, drop your reference images in `docs/references/`, and tell Claude: "Use the mira-dashboard-design skill and the images in docs/references. Start with Prompt 1."
