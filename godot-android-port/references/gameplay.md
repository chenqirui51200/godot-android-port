# Touch adaptation and observable tests

Start with a separate adaptation copy. Walk from the actual main scene through instantiated scenes and autoloads. For every essential action write `scene | action | original input | touch control | observed state change | evidence`. Global script matches or unused TouchScreenButton nodes are hints only. Check `get_vector`, `get_axis`, `_input`, `_unhandled_input`, hard-coded keys, mouse motion, pause menus and custom bindings. A menu click is not a gameplay test.

## Choose a layout

- Platformer: a left/right pair and a separate jump area. Bind `TouchScreenButton.action` to existing gameplay actions inside a CanvasLayer. Give each node a visible texture and a matching Shape2D. Keep tap and continuous hold separate. Do not rename the original InputMap. Hold right while jumping; release either first.
- Top-down: use a left movement stick with a radial dead zone. Clamp length to 1. Map the two axes to the exact project actions. For a camera-relative controller transform only once, in the existing movement code.
- 3D: give look its own right-hand finger. Apply drag deltas, not absolute position, and clamp pitch. Do not multiply event displacement by frame time. Keep fire, jump and menus outside the look region.
- Pointer or strategy UI: separate tap from drag by a threshold in viewport units. Cancel a pending selection when a pinch begins. Test scroll, long press, back navigation, text fields and duplicate clicks caused by simultaneous touch/mouse emulation.

Example: attach to a dedicated Node2D in a CanvasLayer. Feed `direction` to the reviewed movement controller. Do not run another stick over the same region. Position the node in viewport space after accounting for stretch and safe area.

```gdscript
extends Node2D
var owner_id := -1
var direction := Vector2.ZERO
const RADIUS := 96.0

func reset_stick():
    owner_id = -1
    direction = Vector2.ZERO

func _input(e):
    if e is InputEventScreenTouch:
        if not e.pressed or e.canceled:
            if owner_id == e.index:
                reset_stick()
            return
        if owner_id == -1 and make_canvas_position_local(e.position).length() <= RADIUS:
            owner_id = e.index
    elif not (e is InputEventScreenDrag):
        return
    if e.index == owner_id:
        var v = make_canvas_position_local(e.position) / RADIUS
        direction = Vector2.ZERO if v.length() < 0.18 else v.limit_length(1.0)

func _notification(what):
    if what in [NOTIFICATION_APPLICATION_FOCUS_OUT, NOTIFICATION_APPLICATION_PAUSED]:
        reset_stick()
```

Reset on menu entry, scene changes and hiding the layer too. Protect against UI touches captured before gameplay. Recalculate layout on resize; compare both wide and narrow viewports. Test crossed fingers, releasing in reverse order and focus loss while held. Synthetic events test logic but never count as physical multitouch.

## Assertions

Before building, choose a meaningful observable, for example the intended player instance enters the correct level, a held action changes position, and release clears velocity under predictable physics. In the reviewed test copy emit an exact line like `LEVEL_READY` only after the corresponding assertion passes. On failure emit `PORT_FAIL: expected level missing` and quit nonzero. Use `--expect LEVEL_READY`; repeat for further independent conditions. Place markers inside the start window (90 iterations, not 90 seconds). A longer test needs a separate harness. Do not ship test-only shortcuts. Absent a contract, assertions stay untested. A marker is evidence of output, not independent proof of the assertion or APK gameplay.
