---
name: sse
description: >-
  Sequential Strategy Exclusion (SSE) workflow for generating genuinely diverse
  options across multiple rounds instead of generic first-draft ideas. Use when
  the user asks for SSE, wants to explore qualitatively different designs,
  strategies, architectures, colorschemes, or creative approaches, or wants to
  avoid generic AI defaults before committing to a direction.
author: Jarred Barber
---

# Sequential Strategy Exclusion (SSE)

## Instructions

Avoid generic default answers by generating `N` options sequentially (default `N = 4`), where each new round must be qualitatively different from every previous round.

<rules>
- **No cosmetic variations**: Swapping minor details (such as a library name, color shade, or phrasing) while keeping the same underlying approach does not count as a new option.
- **Stay viable**: Every option must still satisfy the user's actual goal and hard constraints. Do not invent unusable novelty just to be different.
- **Work sequentially**: Complete each round before starting the next. Do not plan all `N` options upfront as a flat list.
- **Do not execute yet**: Stop after presenting the options so the user can choose a direction, combine ideas, or request another round.
</rules>

<procedure>
1. **Round 1 (Baseline)**: Propose the straightforward, consensus solution that solves the user's request.
2. **Rounds 2 through N (Forced Exclusion)**: For each subsequent round:
   - State in one short sentence what all previous options share or assume.
   - Propose a new option that explicitly breaks that pattern and takes a qualitatively different approach.
3. **Summary and Selection**: Present all `N` options clearly (with a short label and brief description of how each differs) and wait for the user to pick one or ask for more rounds.
</procedure>
