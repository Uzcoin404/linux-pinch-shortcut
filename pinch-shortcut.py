#!/usr/bin/env python3
"""Alt + mouse wheel -> synthetic pinch gestures on KDE Wayland."""

import asyncio
import math
import time

import evdev
from evdev import UInput, AbsInfo, ecodes as e
import math

# ---------------- tunables ----------------
NOTCH_SCALE  = 0.12          # scale change per wheel notch (linear, same both ways)
TICK         = 1 / 120
MAX_STEP     = 0.50
SETTLE       = 0.075
MIN_HOLD     = 0.18
IDLE_END     = 0.22
SMOOTH_TAU   = 0.035
GAMMA = 0.6      # 0 = linear (harsh zoom out), 1 = exponential (slow zoom out)

W, H, RES = 4000, 3000, 40
CX, CY    = W // 2, H // 2
D0   = 40 * RES              # 1600: start separation (40 mm)
DMIN = 10 * RES              # 400  -> scale 0.25
DMAX = 90 * RES              # 3600 -> scale 2.25 (half = 1800, fits pad)
PER_NOTCH = D0 * NOTCH_SCALE # finger-distance units per notch

VIRT_NAME = "pinch-shortcut virtual touchpad"
PASS_SUFFIX = " (pinch-shortcut passthrough)"
ALT_KEYS = {e.KEY_LEFTALT, e.KEY_RIGHTALT}
REL_WHEEL_HI_RES = getattr(e, "REL_WHEEL_HI_RES", 0x0B)


class VirtualTouchpad:
    def __init__(self):
        cap = {
            e.EV_KEY: [
                e.BTN_LEFT, e.BTN_RIGHT, e.BTN_TOUCH,
                e.BTN_TOOL_FINGER, e.BTN_TOOL_DOUBLETAP,
                e.BTN_TOOL_TRIPLETAP,
            ],
            e.EV_ABS: [
                (e.ABS_X, AbsInfo(0, 0, W, 0, 0, RES)),
                (e.ABS_Y, AbsInfo(0, 0, H, 0, 0, RES)),
                (e.ABS_MT_SLOT, AbsInfo(0, 0, 4, 0, 0, 0)),
                (e.ABS_MT_TRACKING_ID, AbsInfo(0, 0, 65535, 0, 0, 0)),
                (e.ABS_MT_POSITION_X, AbsInfo(0, 0, W, 0, 0, RES)),
                (e.ABS_MT_POSITION_Y, AbsInfo(0, 0, H, 0, 0, RES)),
            ],
        }

        self.ui = UInput(
            cap,
            name=VIRT_NAME,
            vendor=0x1209,
            product=0xA17F,
            version=1,
            input_props=[e.INPUT_PROP_POINTER],
        )
        self.tid = 0

    def _w(self, typ, code, value):
        self.ui.write(typ, code, value)

    def down(self, half):
        self.tid += 2

        # First contact
        self._w(e.EV_ABS, e.ABS_MT_SLOT, 0)
        self._w(e.EV_ABS, e.ABS_MT_TRACKING_ID, self.tid)
        self._w(e.EV_ABS, e.ABS_MT_POSITION_X, CX - half)
        self._w(e.EV_ABS, e.ABS_MT_POSITION_Y, CY)
        self._w(e.EV_ABS, e.ABS_X, CX - half)
        self._w(e.EV_ABS, e.ABS_Y, CY)
        self._w(e.EV_KEY, e.BTN_TOUCH, 1)
        self._w(e.EV_KEY, e.BTN_TOOL_FINGER, 1)
        self.ui.syn()

        # Second contact
        self._w(e.EV_ABS, e.ABS_MT_SLOT, 1)
        self._w(e.EV_ABS, e.ABS_MT_TRACKING_ID, self.tid + 1)
        self._w(e.EV_ABS, e.ABS_MT_POSITION_X, CX + half)
        self._w(e.EV_ABS, e.ABS_MT_POSITION_Y, CY)
        self._w(e.EV_KEY, e.BTN_TOOL_FINGER, 0)
        self._w(e.EV_KEY, e.BTN_TOOL_DOUBLETAP, 1)
        self.ui.syn()

    def move(self, half):
        self._w(e.EV_ABS, e.ABS_MT_SLOT, 0)
        self._w(e.EV_ABS, e.ABS_MT_POSITION_X, CX - half)
        self._w(e.EV_ABS, e.ABS_X, CX - half)

        self._w(e.EV_ABS, e.ABS_MT_SLOT, 1)
        self._w(e.EV_ABS, e.ABS_MT_POSITION_X, CX + half)
        self.ui.syn()

    def up(self):
        self._w(e.EV_ABS, e.ABS_MT_SLOT, 1)
        self._w(e.EV_ABS, e.ABS_MT_TRACKING_ID, -1)
        self._w(e.EV_KEY, e.BTN_TOOL_DOUBLETAP, 0)
        self._w(e.EV_KEY, e.BTN_TOOL_FINGER, 1)
        self.ui.syn()

        self._w(e.EV_ABS, e.ABS_MT_SLOT, 0)
        self._w(e.EV_ABS, e.ABS_MT_TRACKING_ID, -1)
        self._w(e.EV_KEY, e.BTN_TOUCH, 0)
        self._w(e.EV_KEY, e.BTN_TOOL_FINGER, 0)
        self.ui.syn()


class PinchEngine:
    def __init__(self, tp):
        self.tp = tp
        self.active = False
        self.recycle = False

        self.d = float(D0)
        self.target_d = float(D0)
        self.pending = 0.0

        self.t_begin = 0.0
        self.t_input = 0.0
        self.settle_until = 0.0
        self.last_frame = 0.0

    def feed(self, notches):
        if not notches:
            return
        self.pending += float(notches)
        self.t_input = time.monotonic()

    def release(self):
        self.t_input = time.monotonic() - IDLE_END

    def _begin(self, now):
        self.d = float(D0)
        self.target_d = float(D0)
        self.recycle = False
        self.tp.down(int(round(self.d / 2)))
        self.active = True
        self.t_begin = now
        self.last_frame = now
        self.settle_until = now + SETTLE

    def _end(self):
        self.tp.up()
        self.active = False
        self.recycle = False
        self.d = float(D0)
        self.target_d = float(D0)

    def _apply_pending(self):
        if abs(self.pending) < 1e-5:
            self.pending = 0.0
            self.recycle = False
            return

        step = max(-MAX_STEP, min(MAX_STEP, self.pending))
        self.pending -= step

        # Step size shrinks as the fingers close in, softening zoom out.
        size = PER_NOTCH * (self.target_d / D0) ** GAMMA
        nd = self.target_d + step * size

        # At a limit, give the overflow back to `pending` instead of dropping it.
        if nd > DMAX:
            self.pending += (nd - DMAX) / size
            nd = float(DMAX)
        elif nd < DMIN:
            self.pending -= (DMIN - nd) / size
            nd = float(DMIN)

        self.target_d = nd
        self.recycle = ((nd >= DMAX and self.pending > 1e-5) or
                        (nd <= DMIN and self.pending < -1e-5))

    async def run(self):
        while True:
            await asyncio.sleep(TICK)
            now = time.monotonic()

            if not self.active:
                if abs(self.pending) > 1e-5:
                    self._begin(now)
                continue

            dt = min(now - self.last_frame, 0.05)
            self.last_frame = now

            self._apply_pending()
            if now < self.settle_until:
                continue

            alpha = 1.0 - math.exp(-dt / SMOOTH_TAU)
            new_d = self.d + (self.target_d - self.d) * alpha
            if abs(new_d - self.d) >= 0.05:
                self.d = new_d
                self.tp.move(int(round(self.d / 2)))

            reached = abs(self.target_d - self.d) < 1.0

            # Hit the end of the pad range with input still pending: restart
            # the gesture from the center and keep the remaining notches.
            if self.recycle and reached:
                self._end()
                continue

            idle = now - self.t_input > IDLE_END
            held = now - self.t_begin > MIN_HOLD
            if idle and reached and held and abs(self.pending) < 1e-5:
                self._end()


class State:
    def __init__(self, engine):
        self.engine = engine
        self.down = set()
        self.tasks = {}
        self.ignored = set()

    @property
    def alt(self):
        return bool(self.down)

    def key(self, path, code, value):
        was = bool(self.down)

        if value == 1:
            self.down.add((path, code))
        elif value == 0:
            self.down.discard((path, code))

        if was and not self.down:
            self.engine.release()

    def drop_dev(self, path):
        was = bool(self.down)
        self.down = {item for item in self.down if item[0] != path}

        if was and not self.down:
            self.engine.release()


async def pump_keyboard(dev, state):
    try:
        for code in dev.active_keys():
            if code in ALT_KEYS:
                state.key(dev.path, code, 1)

        async for ev in dev.async_read_loop():
            if ev.type == e.EV_KEY and ev.code in ALT_KEYS:
                state.key(dev.path, ev.code, ev.value)

    except OSError:
        pass
    finally:
        state.drop_dev(dev.path)
        dev.close()


async def pump_mouse(dev, state):
    caps = dev.capabilities()
    rel_caps = caps.get(e.EV_REL, [])
    has_hires = REL_WHEEL_HI_RES in rel_caps

    ui = UInput.from_device(dev, name=dev.name + PASS_SUFFIX)
    dev.grab()

    try:
        async for ev in dev.async_read_loop():
            if ev.type == e.EV_KEY and ev.code in ALT_KEYS:
                state.key(dev.path, ev.code, ev.value)

            if ev.type == e.EV_REL and state.alt:
                if ev.code == REL_WHEEL_HI_RES:
                    state.engine.feed(ev.value / 120.0)
                    continue

                if ev.code == e.REL_WHEEL:
                    if not has_hires:
                        state.engine.feed(float(ev.value))
                    continue

            if ev.type == e.EV_SYN:
                if ev.code == e.SYN_REPORT:
                    ui.syn()
                continue

            ui.write(ev.type, ev.code, ev.value)

    except OSError:
        pass
    finally:
        state.drop_dev(dev.path)

        try:
            dev.ungrab()
        except OSError:
            pass

        ui.close()
        dev.close()


def classify(dev):
    caps = dev.capabilities()
    keys = caps.get(e.EV_KEY, [])
    rel = caps.get(e.EV_REL, [])

    has_wheel = (
        e.REL_WHEEL in rel or REL_WHEEL_HI_RES in rel
    )

    if has_wheel and e.BTN_LEFT in keys and e.EV_ABS not in caps:
        return "mouse"

    if e.KEY_LEFTALT in keys and e.KEY_A in keys:
        return "keyboard"

    return None


async def scanner(state):
    while True:
        paths = set(evdev.list_devices())
        state.ignored &= paths

        for path in paths:
            task = state.tasks.get(path)
            if (task and not task.done()) or path in state.ignored:
                continue

            try:
                dev = evdev.InputDevice(path)
            except OSError:
                continue

            if dev.name == VIRT_NAME or dev.name.endswith(PASS_SUFFIX):
                dev.close()
                state.ignored.add(path)
                continue

            kind = classify(dev)

            if kind == "mouse":
                state.tasks[path] = asyncio.create_task(
                    pump_mouse(dev, state)
                )
            elif kind == "keyboard":
                state.tasks[path] = asyncio.create_task(
                    pump_keyboard(dev, state)
                )
            else:
                state.ignored.add(path)
                dev.close()

        await asyncio.sleep(2)


async def main():
    tp = VirtualTouchpad()
    engine = PinchEngine(tp)
    state = State(engine)

    try:
        await asyncio.gather(engine.run(), scanner(state))
    finally:
        tp.ui.close()


if __name__ == "__main__":
    asyncio.run(main())
