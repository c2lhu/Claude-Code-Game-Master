---
type: Module
title: The graphical panel
description: Why the browser panel is read-only and local, what it must never show, and how a change in a campaign file becomes an animation.
sources:
  - { resource: /lib/ui_state.py }
  - { resource: /lib/ui_server.py }
  - { resource: /ui/panel.html }
---

# The graphical panel

`bash tools/gm-ui.sh` serves one page beside the terminal. The game does not know it exists.

## It shows the player's side only

`ui_state.build_state` is an allow-list. Notes, plots, clocks and consequences hold the GM's
secrets and are never read; an enemy is described by how hurt it looks, never by hit points.
Dice in the page are try-out only: a real roll may be a hidden one, so none is shown.

## A change becomes motion by comparing two states

The game tools emit no events. The server watches the size and time of a few campaign files
and streams a whole new state; the page compares it with the one on screen (`react`) and
animates the difference. A new animation therefore needs a field in the state, not a hook in
a game tool. The try-out buttons change a copy of the state in the page, nothing on disk.

## Local by construction

It binds to 127.0.0.1, answers GET only, and refuses a request whose Host is not localhost,
so another site cannot read the campaign through the browser.
