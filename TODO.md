# TODO

## Views and screenshots (asked for from jigdaw, 2026-12-19)

JigDAW compares its browser host, Jiggy, with REAPER by eye, using screenshots of REAPER's
views. None of these views can be reached through the MCP tools today. Each was opened by
calling reapy directly from this repository's venv, which works but is not available to an
agent that has only the MCP connection.

- **Run an action by command id.** `Main_OnCommand(id, 0)` and, for named actions,
  `NamedCommandLookup`. One generic tool covers most of the items below and anything not
  thought of yet. Also `GetToggleCommandState`, so a toggle such as the mixer (40078) can
  be set to a state rather than flipped.
- **Show and hide views**: the mixer (40078), the MIDI editor for a given item (select it,
  then 40153), the FX chain or a floating FX window for a track and slot
  (`TrackFX_Show(track, fx, 1)` for the chain, `3` for floating, `0` and `2` to hide),
  the routing window for a track, and the project bay. A tool for each, or a `show_view`
  tool taking a name.
- **Close the MIDI editor** (`MIDIEditor_OnCommand(MIDIEditor_GetActive(), 2)`).
- **Select an item or track** without changing anything else, since many actions act on
  the selection.
- **Scroll and zoom the arrange view** to a time range (`GetSet_ArrangeView2`) and to fit
  the project (40295), so a screenshot shows the material rather than an empty stretch
  of timeline. The project open when this was written was scrolled to bar 22.
- **A screenshot tool**, returning a PNG of the main window or of a named window (the
  mixer when undocked, a MIDI editor, an FX window). On Linux under X11, jigdaw does this
  outside REAPER with `xdotool search --onlyvisible --name <title>` and
  `import -window <id>` (jigdaw `bin/screenshot.js`). Undocked windows carry predictable
  titles: `MIDI take: <take name>`, `FX: Track <n> "<name>"`, `Mixer`.
- **List REAPER's open windows** with their titles, so a client knows what it can capture
  and what it has left open.
- **Name the mouse modifier behaviours.** `GetMouseModifier(context, flag)` returns a behaviour
  as a number with a suffix (`"7 m"` for a plain left drag in `MM_CTX_TRACK`, `"14 m"` with
  Shift, `"1 m"` with Ctrl, read 2026-12-19), not its name, so a client cannot tell what a
  drag on an empty track does without the Mouse Modifiers preferences page. A tool returning
  each context's behaviours by name (the table REAPER shows there) would let jigdaw follow
  Reaper's pointer gestures as it follows its keys.
