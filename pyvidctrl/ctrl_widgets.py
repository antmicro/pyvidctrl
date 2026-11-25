import curses
import math
import string
from fcntl import ioctl

from v4l2 import *

from .widgets import *

KEY_ESCAPE = "\x1b"


class CtrlWidget(Row):
    """
    Base control widget class
    Each CtrlWidget is a label with a name of
    its control and another label with text
    'Not implemented!'. Child CtrlWidgets should
    replace that with their specific widget.
    """

    show_statusline = False

    # GridEditor shown in place of the list of controls, if any
    editor = None

    def __init__(self, device, ctrl):
        self.device = device
        self.ctrl = ctrl

        self.name = ctrl.name.decode("utf-8")
        self.label = Label(self.name)
        self.widget = Label("Not implemented!", align="center")

        self._statusline = Label("Statusline")

        super().__init__(self.label, Label(""), self.widget, columns=(4, 1, 4))

    @staticmethod
    def create(device, ctrl):
        """
        Creates and returns CtrlWidget depending
        on type of the passed ctrl
        """

        if ctrl.type in ArrayCtrl.ELEMENT_TYPES and (
                ctrl.nr_of_dims > 0 or ctrl.type >= V4L2_CTRL_COMPOUND_TYPES):
            return ArrayCtrl(device, ctrl)
        if ctrl.nr_of_dims > 0:
            return UnsupportedCtrl(device, ctrl)

        return {
            V4L2_CTRL_TYPE_INTEGER: IntCtrl,
            V4L2_CTRL_TYPE_BOOLEAN: BoolCtrl,
            V4L2_CTRL_TYPE_MENU: MenuCtrl,
            V4L2_CTRL_TYPE_BUTTON: ButtonCtrl,
            V4L2_CTRL_TYPE_INTEGER64: Int64Ctrl,
            V4L2_CTRL_TYPE_CTRL_CLASS: CtrlClassCtrl,
            V4L2_CTRL_TYPE_STRING: StringCtrl,
            V4L2_CTRL_TYPE_BITMASK: BitmaskCtrl,
            V4L2_CTRL_TYPE_INTEGER_MENU: IntMenuCtrl,
            V4L2_CTRL_TYPE_RECT: RectCtrl,
            V4L2_CTRL_TYPE_AREA: AreaCtrl,
        }.get(ctrl.type, UnsupportedCtrl)(device, ctrl)

    @property
    def value(self):
        gctrl = v4l2_control()
        gctrl.id = self.ctrl.id

        try:
            ioctl(self.device, VIDIOC_G_CTRL, gctrl)
        except OSError:
            return None

        return gctrl.value

    @value.setter
    def value(self, value):
        sctrl = v4l2_control()
        sctrl.id = self.ctrl.id
        sctrl.value = value

        try:
            ioctl(self.device, VIDIOC_S_CTRL, sctrl)
        except OSError:
            # can fail as some controls can be read-only
            # both explicitly (by setting flag) or implicitly
            return

    def query(self):
        """Re-queries entire control to update its flags"""

        ctrl = v4l2_query_ext_ctrl()
        ctrl.id = self.ctrl.id
        ioctl(self.device, VIDIOC_QUERY_EXT_CTRL, ctrl)
        self.ctrl = ctrl

    @property
    def is_storable(self):
        """
        Whether the control holds a value worth storing in a config file.
        Buttons have no value, write-only controls cannot be read and
        read-only controls cannot be restored.
        """

        return (self.ctrl.type != V4L2_CTRL_TYPE_BUTTON
                and not self.ctrl.flags &
                (V4L2_CTRL_FLAG_WRITE_ONLY | V4L2_CTRL_FLAG_READ_ONLY))

    @property
    def is_settable(self):
        """
        Whether the control can be safely set as part of a bulk operation
        (resetting to defaults, restoring). Buttons are excluded, as any
        write to them performs their action, regardless of the value.
        Flags are re-queried first, as they can depend on other controls.
        """

        self.query()
        return (self.ctrl.type != V4L2_CTRL_TYPE_BUTTON
                and not self.ctrl.flags &
                (V4L2_CTRL_FLAG_DISABLED | V4L2_CTRL_FLAG_GRABBED
                 | V4L2_CTRL_FLAG_READ_ONLY | V4L2_CTRL_FLAG_INACTIVE))

    def reset_to_default(self):
        """Sets the control to its default value"""

        self.value = self.ctrl.default

    def update(self):
        """
        Updates child widgets with its value
        Also re-query entire control to update flags
        """

        self.query()

        v = self.value
        for w in self.widgets:
            w.value = v

    def get_flags_str(self):
        flags = self.ctrl.flags
        ret = []
        if flags & V4L2_CTRL_FLAG_DISABLED:
            ret.append("disabled")
        if flags & V4L2_CTRL_FLAG_GRABBED:
            ret.append("grabbed")
        if flags & V4L2_CTRL_FLAG_READ_ONLY:
            ret.append("read only")
        if flags & V4L2_CTRL_FLAG_UPDATE:
            ret.append("update")
        if flags & V4L2_CTRL_FLAG_INACTIVE:
            ret.append("inactive")
        if flags & V4L2_CTRL_FLAG_SLIDER:
            ret.append("slider")
        if flags & V4L2_CTRL_FLAG_WRITE_ONLY:
            ret.append("write only")
        if flags & V4L2_CTRL_FLAG_VOLATILE:
            ret.append("volatile")
        if flags & V4L2_CTRL_FLAG_HAS_PAYLOAD:
            ret.append("has payload")
        if flags & V4L2_CTRL_FLAG_EXECUTE_ON_WRITE:
            ret.append("execute on write")
        if flags & V4L2_CTRL_FLAG_MODIFY_LAYOUT:
            ret.append("modify layout")
        if flags & V4L2_CTRL_FLAG_DYNAMIC_ARRAY:
            ret.append("dynamic array")
        if flags & V4L2_CTRL_FLAG_HAS_WHICH_MIN_MAX:
            ret.append("has min max")

        return ", ".join(ret)

    @property
    def statusline(self):
        return self._statusline

    def toggle_statusline(self):
        CtrlWidget.show_statusline = not CtrlWidget.show_statusline

    def draw_statusline(self, window):
        _, w = window.getmaxyx()

        self.statusline.draw(window, w, 1, 0, 0,
                             curses.color_pair(3) | curses.A_REVERSE)

    def draw(self, window, w, h, x, y, color):
        """Updates itself and then draws"""

        self.update()
        super().draw(window, w, h, x, y, color)


class IntCtrl(CtrlWidget):
    """
    Integer type control widget
    Uses LabeledBar to display its value
    """

    def __init__(self, device, ctrl):
        super().__init__(device, ctrl)
        self.bar = BarLabeled(ctrl.minimum, ctrl.maximum, self.value)
        self.widgets[2] = self.bar

    def change_step(self, x):
        self.set_value(self.value + x * self.ctrl.step)

    def change_percent(self, x):
        one_percent = (round((self.ctrl.maximum - self.ctrl.minimum) / 100)
                       or self.ctrl.step)
        self.set_value(self.value + x * one_percent)

    def set_value(self, value):
        if value < self.ctrl.minimum:
            self.value = self.ctrl.minimum
        elif self.ctrl.maximum < value:
            self.value = self.ctrl.maximum
        else:
            self.value = int(value)

    @property
    def statusline(self):
        minimum = self.ctrl.minimum
        maximum = self.ctrl.maximum
        step = self.ctrl.step
        default = self.ctrl.default
        value = self.value
        flags = self.get_flags_str()
        return Label(", ".join((
            "type=Integer",
            f"{minimum=}",
            f"{maximum=}",
            f"{step=}",
            f"{default=}",
            f"{value=}",
            f"{flags=}",
        )))


class BoolCtrl(CtrlWidget):
    """
    Boolean type control widget
    Uses TrueFalse to display its value
    """

    def __init__(self, device, ctrl):
        super().__init__(device, ctrl)
        self.widgets[2] = TrueFalse(self.value)

    def true(self):
        self.value = True

    def false(self):
        self.value = False

    def neg(self):
        self.value = not self.value

    @property
    def statusline(self):
        default = self.ctrl.default
        value = self.value
        flags = self.get_flags_str()
        return Label(", ".join((
            "type=Boolean",
            f"{default=}",
            f"{value=}",
            f"{flags=}",
        )))


class MenuCtrl(CtrlWidget):
    """
    Menu type control widget
    Uses Menu to display its value
    """

    def __init__(self, device, ctrl):
        super().__init__(device, ctrl)

        querymenu = v4l2_querymenu()
        querymenu.id = ctrl.id

        options = {}
        for i in range(ctrl.minimum, ctrl.maximum + 1):
            querymenu.index = i
            try:
                ioctl(device, VIDIOC_QUERYMENU, querymenu)
                options[i] = self.menu_item(querymenu)
            except OSError:
                # querymenu can fail for given index, but there can
                # still be more valid indexes
                pass

        self.menu = Menu(options)
        self.widgets[2] = self.menu

    @staticmethod
    def menu_item(querymenu):
        """Returns displayed text of the queried menu item"""

        # drivers don't always use valid UTF-8 in menu item names
        return querymenu.name.decode("utf-8", errors="replace")

    def next(self):
        """Selects next option"""

        self.menu.next()
        self.value = self.menu.value

    def prev(self):
        """Selects previous option"""

        self.menu.prev()
        self.value = self.menu.value

    @property
    def statusline(self):
        minimum = self.ctrl.minimum
        maximum = self.ctrl.maximum
        default = self.ctrl.default
        value = self.value
        flags = self.get_flags_str()
        return Label(", ".join((
            "type=Menu",
            f"{minimum=}",
            f"{maximum=}",
            f"{default=}",
            f"{value=}",
            f"{flags=}",
        )))


class ButtonCtrl(CtrlWidget):
    """
    Button type control widget
    Uses Button with 'Click me' text
    """

    def __init__(self, device, ctrl):
        super().__init__(device, ctrl)
        self.widgets[2] = Button("Click me")

    def click(self):
        """
        Button type controls need to set its
        value to 1, and after a while they reset
        themselves to 0
        """

        self.value = 1

    @property
    def value(self):
        return 0

    @value.setter
    def value(self, value):
        """
        Same as default, but needs to be here, as
        property method is reimplemented
        """

        sctrl = v4l2_control()
        sctrl.id = self.ctrl.id
        sctrl.value = value

        try:
            ioctl(self.device, VIDIOC_S_CTRL, sctrl)
        except OSError:
            return

    @property
    def statusline(self):
        flags = self.get_flags_str()
        return Label(f"type=Button, {flags=}")


class Int64Ctrl(IntCtrl):
    """
    Integer64 type control widget
    Same as Integer one, except for statusline
    """

    @property
    def value(self):
        ectrl = v4l2_ext_control()
        ectrl.id = self.ctrl.id

        ectrls = v4l2_ext_controls()
        ectrls.controls = ctypes.pointer(ectrl)
        ectrls.count = 1

        try:
            ioctl(self.device, VIDIOC_G_EXT_CTRLS, ectrls)
        except OSError:
            return None

        return ectrl.value64

    @value.setter
    def value(self, value):
        ectrl = v4l2_ext_control()
        ectrl.id = self.ctrl.id
        ectrl.value64 = value

        ectrls = v4l2_ext_controls()
        ectrls.controls = ctypes.pointer(ectrl)
        ectrls.count = 1

        try:
            ioctl(self.device, VIDIOC_S_EXT_CTRLS, ectrls)
        except OSError:
            # can fail as some controls can be read-only
            # both explicitly (by setting flag) or implicitly
            return

    @property
    def statusline(self):
        minimum = self.ctrl.minimum
        maximum = self.ctrl.maximum
        step = self.ctrl.step
        default = self.ctrl.default
        value = self.value
        flags = self.get_flags_str()
        return Label(", ".join((
            "type=Integer64",
            f"{minimum=}",
            f"{maximum=}",
            f"{step=}",
            f"{default=}",
            f"{value=}",
            f"{flags=}",
        )))


class CtrlClassCtrl(CtrlWidget):
    """
    Control Class control widget
    Removes second widget to show just its name,
    as it's just a category name control
    """

    def __init__(self, device, ctrl):
        super().__init__(device, ctrl)
        self.widgets = [Label(self.name, align="center")]
        self.columns = (1, )


class StringCtrl(CtrlWidget):
    """
    String type control widget
    Uses TextField to display its value.
    Enter key toggles edit mode and Escape aborts edit mode and
    restores previous text.

    String type controls use minimum and maximum fields to limit
    number of characters stored.
    The limits are expressed in bytes of the UTF-8 encoded text.
    When upper limit is reached, then further keys are ignored
    (except Enter and Escape).
    When minimum number of characters is not present, then spaces
    are appended at the end. Spaces are also appended so that the number
    of characters above minimum is a multiple of step, as required.
    """

    def __init__(self, device, ctrl):
        super().__init__(device, ctrl)
        self.text_field = TextField(self.value)
        self.widgets[2] = self.text_field

    def get_string(self, which=V4L2_CTRL_WHICH_CUR_VAL):
        """
        Returns current value of the control, or other one depending on
        `which` (e.g. V4L2_CTRL_WHICH_DEF_VAL for the default value)
        """

        buf = ctypes.create_string_buffer(self.ctrl.elem_size)

        ectrl = v4l2_ext_control()
        ectrl.id = self.ctrl.id
        ectrl.size = self.ctrl.elem_size
        ectrl.ptr = ctypes.addressof(buf)

        ectrls = v4l2_ext_controls()
        ectrls.which = which
        ectrls.controls = ctypes.pointer(ectrl)
        ectrls.count = 1

        try:
            ioctl(self.device, VIDIOC_G_EXT_CTRLS, ectrls)
        except OSError:
            return None

        return buf.value.decode("utf-8", errors="replace")

    @property
    def value(self):
        return self.get_string()

    def reset_to_default(self):
        default = self.get_string(V4L2_CTRL_WHICH_DEF_VAL)
        if default is not None:
            self.value = default

    @value.setter
    def value(self, value):
        value = str(value).encode("utf-8")
        value += b" " * (self.ctrl.minimum - len(value))
        if self.ctrl.step > 1:
            value += b" " * (-(len(value) - self.ctrl.minimum) %
                             self.ctrl.step)

        ectrl = v4l2_ext_control()
        ectrl.id = self.ctrl.id
        ectrl.string = value
        ectrl.size = self.ctrl.elem_size

        ectrls = v4l2_ext_controls()
        ectrls.controls = ctypes.pointer(ectrl)
        ectrls.count = 1

        try:
            ioctl(self.device, VIDIOC_S_EXT_CTRLS, ectrls)
        except OSError:
            # can fail as some controls can be read-only
            # both explicitly (by setting flag) or implicitly
            return

    def on_keypress(self, key):
        in_edit = self.text_field.in_edit

        if in_edit and key == "\n":
            self.text_field.edit()
            self.value = self.text_field.buffer
        elif in_edit and ord(key) == curses.KEY_BACKSPACE:
            self.text_field.buffer = self.text_field.buffer[:-1]
        elif in_edit and key == KEY_ESCAPE:
            self.text_field.abort()
        elif in_edit:
            buffer = self.text_field.buffer + key
            if len(buffer.encode("utf-8")) <= self.ctrl.maximum:
                self.text_field.buffer = buffer
        elif key == "\n":
            self.text_field.edit()
        else:
            return super().on_keypress(key)

    @property
    def statusline(self):
        minimum = self.ctrl.minimum
        maximum = self.ctrl.maximum
        default = self.get_string(V4L2_CTRL_WHICH_DEF_VAL)
        value = self.value
        flags = self.get_flags_str()
        return Label(", ".join((
            "type=String",
            f"{minimum=}",
            f"{maximum=}",
            f"{default=}",
            f"{value=}",
            f"{flags=}",
        )))


class BitmaskCtrl(CtrlWidget):
    """
    Bitmask type control widget
    Uses TextField to display its value.
    Limits possible characters to valid hex digits.
    """

    class BitmaskEditWidget(Widget):

        def __init__(self, value=0):
            self.value = value
            self.in_edit = False
            self.selected = 0

        def draw(self, window, w, h, x, y, color):
            render = (self.buffer if self.in_edit else self.value.to_bytes(
                4, "big").hex())

            if self.in_edit:
                left_w = (w - len(render) + 1) // 2
                safe_addstr(window, y, x, " " * left_w, color)
                x += left_w

                sel = self.selected

                safe_addstr(window, y, x, render[:sel], color)
                x += sel
                safe_addstr(window, y, x, render[sel],
                            color | curses.A_REVERSE)
                x += 1
                safe_addstr(window, y, x, render[sel + 1:], color)
                x += len(render) - sel - 1

                right_w = w - len(render) - left_w
                safe_addstr(window, y, x, " " * right_w, color)
            else:
                safe_addstr(window, y, x, render.center(w), color)

        def set(self, char):
            sel = self.selected
            self.buffer = self.buffer[:sel] + char + self.buffer[sel + 1:]

        def next(self):
            if self.in_edit:
                self.selected = min(self.selected + 1, 7)

        def prev(self):
            if self.in_edit:
                self.selected = max(self.selected - 1, 0)

        def inc(self):
            if self.in_edit:
                sel = self.selected
                self.set(hex((int(self.buffer[sel], 16) + 1) % 16)[2:])
            else:
                return True

        def dec(self):
            if self.in_edit:
                sel = self.selected
                self.set(hex((int(self.buffer[sel], 16) - 1) % 16)[2:])
            else:
                return True

        def edit(self):
            """
            Switches from non-edit to edit mode
            and vice versa. Copies previous text
            to the `buffer` field, which should
            be modified. On exit from edit mode
            it copies `buffer` to `value`.
            """

            if not self.in_edit:
                self.buffer = self.value.to_bytes(4, "big").hex()
                self.in_edit = True
            else:
                self.value = int.from_bytes(bytes.fromhex(self.buffer), "big")
                self.in_edit = False

        def abort(self):
            """
            Aborts edit mode clearing buffer
            and restoring previous value.
            """

            self.in_edit = False
            self.buffer = self.value.to_bytes(4, "big").hex()

    def __init__(self, device, ctrl):
        super().__init__(device, ctrl)
        self.edit_widget = BitmaskCtrl.BitmaskEditWidget(self.value)
        self.widgets[2] = self.edit_widget

    @property
    def value(self):
        ectrl = v4l2_ext_control()
        ectrls = v4l2_ext_controls()
        ectrl.id = self.ctrl.id
        ectrls.controls = ctypes.pointer(ectrl)
        ectrls.count = 1

        try:
            ioctl(self.device, VIDIOC_G_EXT_CTRLS, ectrls)
        except OSError:
            return None

        return ectrl.value64

    @value.setter
    def value(self, value):
        ectrl = v4l2_ext_control()
        ectrl.id = self.ctrl.id
        ectrl.value64 = value

        ectrls = v4l2_ext_controls()
        ectrls.controls = ctypes.pointer(ectrl)
        ectrls.count = 1

        try:
            ioctl(self.device, VIDIOC_S_EXT_CTRLS, ectrls)
        except OSError:
            # can fail as some controls can be read-only
            # both explicitly (by setting flag) or implicitly
            return

    def on_keypress(self, key):
        ALLOWED_CHARS = string.hexdigits
        in_edit = self.edit_widget.in_edit

        if in_edit and key == "\n":
            self.edit_widget.edit()
            self.value = self.edit_widget.value
        elif in_edit and key == KEY_ESCAPE:
            self.edit_widget.abort()
        elif in_edit and key in ALLOWED_CHARS:
            self.edit_widget.set(key)
            self.next()
        elif key == "\n":
            self.edit_widget.edit()
        else:
            return super().on_keypress(key)

    def next(self):
        self.edit_widget.next()

    def prev(self):
        self.edit_widget.prev()

    def inc(self):
        return self.edit_widget.inc()

    def dec(self):
        return self.edit_widget.dec()

    @property
    def statusline(self):
        minimum = self.ctrl.minimum
        maximum = self.ctrl.maximum
        default = self.ctrl.default
        value = self.value
        flags = self.get_flags_str()
        return Label(", ".join((
            "type=Bitmask",
            f"{minimum=}",
            f"{maximum=}",
            f"{default=}",
            f"{value=}",
            f"{flags=}",
        )))


class IntMenuCtrl(MenuCtrl):
    """
    IntegerMenu type control widget
    Just like MenuCtrl, but its items are 64-bit numbers instead of text.
    """

    @staticmethod
    def menu_item(querymenu):
        return querymenu.value

    @property
    def statusline(self):
        minimum = self.ctrl.minimum
        maximum = self.ctrl.maximum
        default = self.ctrl.default
        value = self.value
        flags = self.get_flags_str()
        return Label(", ".join((
            "type=IntMenu",
            f"{minimum=}",
            f"{maximum=}",
            f"{default=}",
            f"{value=}",
            f"{flags=}",
        )))


class UnsupportedCtrl(CtrlWidget):
    """
    Widget for controls of types that cannot be displayed or edited,
    e.g. stateless codec parameters. Shows the type of the control,
    so that it doesn't silently disappear from the list.
    """

    def __init__(self, device, ctrl):
        super().__init__(device, ctrl)
        self.widgets[2] = Label(f"Unsupported type 0x{ctrl.type:x}",
                                align="center")

    @property
    def value(self):
        return None

    @value.setter
    def value(self, value):
        pass

    @property
    def is_storable(self):
        return False

    @property
    def is_settable(self):
        return False

    @property
    def statusline(self):
        dims = "".join(f"[{d}]" for d in self.ctrl.dims[:self.ctrl.nr_of_dims])
        flags = self.get_flags_str()
        return Label(", ".join((
            f"type=0x{self.ctrl.type:x}",
            f"{dims=}",
            f"elem_size={self.ctrl.elem_size}",
            f"{flags=}",
        )))


class CompoundCtrl(CtrlWidget):
    """
    Base widget for controls holding multiple integer values,
    i.e. arrays and structures. Shows a summary of the value
    and opens a GridEditor on Enter. The edited value is written
    to the device when changes are applied in the editor.

    Subclasses implement:
    - `make_buffer()` returning a ctypes object to read the payload into,
    - `from_buffer(buf, size)` and `to_buffer(value)` converting
      between the payload and the value (as stored in config files),
    - `make_editor(value)` returning a GridEditor for the value,
    - `from_cells(values)` converting values of the editor's cells,
    - `summarize(value)` returning text displayed in the list.
    """

    def __init__(self, device, ctrl):
        super().__init__(device, ctrl)
        self.summary = Label("", align="center")
        self.widgets[2] = self.summary

    @property
    def read_only(self):
        return bool(self.ctrl.flags & V4L2_CTRL_FLAG_READ_ONLY)

    def transfer(self, request, buf, which=V4L2_CTRL_WHICH_CUR_VAL):
        """Gets or sets the payload, returns its size. Raises OSError."""

        ectrl = v4l2_ext_control()
        ectrl.id = self.ctrl.id
        ectrl.size = ctypes.sizeof(buf)
        ectrl.ptr = ctypes.addressof(buf)

        ectrls = v4l2_ext_controls()
        ectrls.which = which
        ectrls.controls = ctypes.pointer(ectrl)
        ectrls.count = 1

        ioctl(self.device, request, ectrls)
        return ectrl.size

    def get(self, which=V4L2_CTRL_WHICH_CUR_VAL):
        """
        Returns current value of the control, or other one depending on
        `which` (e.g. V4L2_CTRL_WHICH_DEF_VAL for the default value)
        """

        buf = self.make_buffer()
        try:
            size = self.transfer(VIDIOC_G_EXT_CTRLS, buf, which)
        except OSError:
            return None

        return self.from_buffer(buf, size)

    @property
    def value(self):
        return self.get()

    @value.setter
    def value(self, value):
        try:
            self.transfer(VIDIOC_S_EXT_CTRLS, self.to_buffer(value))
        except (OSError, KeyError, TypeError, ValueError):
            # can fail as some controls can be read-only, or the value
            # (e.g. from a config file) can be incompatible
            return

    def reset_to_default(self):
        default = self.get(V4L2_CTRL_WHICH_DEF_VAL)
        if default is not None:
            self.value = default

    def update(self):
        self.query()
        value = self.value
        self.summary.text = "?" if value is None else self.summarize(value)

    def open_editor(self):
        value = self.value
        if value is not None:
            self.editor = self.make_editor(value)

    def close_editor(self, values):
        if values is not None:
            try:
                buf = self.to_buffer(self.from_cells(values))
                self.transfer(VIDIOC_S_EXT_CTRLS, buf)
            except OSError as e:
                # keep the editor open, so that changes aren't lost
                self.editor.message = f"Failed to apply: {e.strerror}"
                return

        self.editor = None

    def on_keypress(self, key):
        if self.editor is not None:
            # editor consumes all the keys
            self.editor.on_keypress(key)
            return

        return super().on_keypress(key)


class ArrayCtrl(CompoundCtrl):
    """
    Array of integers control widget
    Shows dimensions and elements of the array, which can be edited
    in a GridEditor, with the last dimension laid out as columns.
    Elements can be added and removed in dynamic arrays.
    """

    ELEMENT_TYPES = {
        V4L2_CTRL_TYPE_INTEGER: ("S32", ctypes.c_int32),
        V4L2_CTRL_TYPE_INTEGER64: ("S64", ctypes.c_int64),
        V4L2_CTRL_TYPE_U8: ("U8", ctypes.c_uint8),
        V4L2_CTRL_TYPE_U16: ("U16", ctypes.c_uint16),
        V4L2_CTRL_TYPE_U32: ("U32", ctypes.c_uint32),
    }

    # number of elements shown in the summary
    SUMMARY_ELEMS = 64

    def __init__(self, device, ctrl):
        super().__init__(device, ctrl)
        self.type_name, self.ctype = ArrayCtrl.ELEMENT_TYPES[ctrl.type]
        self.dims = list(ctrl.dims[:ctrl.nr_of_dims]) or [1]

    @property
    def is_dynamic(self):
        return bool(self.ctrl.flags & V4L2_CTRL_FLAG_DYNAMIC_ARRAY)

    @property
    def dims_str(self):
        return "".join(f"[{d}]" for d in self.dims)

    def index(self, i):
        """Returns indexes of the element at position `i`"""

        idx = []
        for d in reversed(self.dims):
            idx.append(i % d)
            i //= d
        return idx[::-1]

    def make_buffer(self):
        # dynamic arrays can be resized up to their full dimensions
        n = math.prod(self.dims) if self.is_dynamic else self.ctrl.elems
        return (self.ctype * n)()

    def from_buffer(self, buf, size):
        return list(buf[:size // ctypes.sizeof(self.ctype)])

    def to_buffer(self, value):
        value = list(value)
        if not self.is_dynamic and len(value) != self.ctrl.elems:
            raise ValueError(f"Expected {self.ctrl.elems} elements")
        return (self.ctype * len(value))(*value)

    def from_cells(self, values):
        return values

    def summarize(self, value):
        text = ", ".join(map(str, value[:ArrayCtrl.SUMMARY_ELEMS]))
        if len(value) > ArrayCtrl.SUMMARY_ELEMS:
            text += ", …"
        return f"{self.type_name}{self.dims_str}: {text}"

    def make_editor(self, value):
        c = self.ctrl
        cells = [
            Cell(v, c.minimum, c.maximum, c.step, c.default) for v in value
        ]

        if len(self.dims) > 1:
            row_len = self.dims[-1]
            row_label = lambda i: "".join(f"[{x}]" for x in self.index(i)[:-1])
        else:
            # one dimensional arrays are wrapped to fit the screen
            row_len = None
            row_label = lambda i: f"[{i}]"

        return GridEditor(
            f"{self.name}: {self.type_name}{self.dims_str}",
            cells,
            self.close_editor,
            row_len=row_len,
            row_label=row_label,
            cell_label=lambda i: "".join(f"[{x}]" for x in self.index(i)),
            read_only=self.read_only,
            resizable=self.is_dynamic,
            max_cells=math.prod(self.dims),
        )

    @property
    def statusline(self):
        minimum = self.ctrl.minimum
        maximum = self.ctrl.maximum
        step = self.ctrl.step
        default = self.ctrl.default
        flags = self.get_flags_str()
        return Label(", ".join((
            f"type={self.type_name} Array",
            f"dims={self.dims_str}",
            f"elems={self.ctrl.elems}",
            f"{minimum=}",
            f"{maximum=}",
            f"{step=}",
            f"{default=}",
            f"{flags=}",
        )))


class StructCtrl(CompoundCtrl):
    """
    Base widget for controls holding a structure of integers,
    given as a ctypes Structure in STRUCT. Fields are edited
    in a single row of a GridEditor. Values are stored as
    dictionaries of fields.
    """

    STRUCT = None
    TYPE_NAME = None

    @property
    def fields(self):
        return [name for name, _ in self.STRUCT._fields_]

    def make_buffer(self):
        return self.STRUCT()

    def from_buffer(self, buf, size):
        return {f: getattr(buf, f) for f in self.fields}

    def to_buffer(self, value):
        return self.STRUCT(**{f: value[f] for f in self.fields})

    def from_cells(self, values):
        return dict(zip(self.fields, values))

    def limits(self):
        """Returns minimum and maximum values reported by the driver"""

        if not self.ctrl.flags & V4L2_CTRL_FLAG_HAS_WHICH_MIN_MAX:
            return None, None

        return (self.get(V4L2_CTRL_WHICH_MIN_VAL),
                self.get(V4L2_CTRL_WHICH_MAX_VAL))

    def type_limits(self, field):
        """Returns minimum and maximum values allowed by the field type"""

        ctype = dict(self.STRUCT._fields_)[field]
        bits = ctypes.sizeof(ctype) * 8
        if ctype(-1).value < 0:
            return -(1 << (bits - 1)), (1 << (bits - 1)) - 1
        return 0, (1 << bits) - 1

    def make_editor(self, value):
        minimum, maximum = self.limits()
        default = self.get(V4L2_CTRL_WHICH_DEF_VAL) or value

        cells = []
        for f in self.fields:
            lo, hi = self.type_limits(f)
            # Limits reported for compound controls aren't enforced by the
            # kernel and aren't always meaningful for all of the fields,
            # e.g. maximum left of 0 with default left of 200,
            # so use them only if they are consistent with the values.
            if (minimum is not None and maximum is not None
                    and minimum[f] <= value[f] <= maximum[f]
                    and minimum[f] <= default[f] <= maximum[f]):
                lo, hi = minimum[f], maximum[f]
            cells.append(Cell(value[f], lo, hi, 1, default[f]))

        return GridEditor(
            f"{self.name}: {self.TYPE_NAME}",
            cells,
            self.close_editor,
            row_len=len(cells),
            col_labels=self.fields,
            row_label=lambda i: "",
            cell_label=lambda i: self.fields[i],
            read_only=self.read_only,
        )

    @property
    def statusline(self):
        info = [f"type={self.TYPE_NAME}"]
        value = self.value
        if value is not None:
            info.append(f"value={self.summarize(value)}")
        default = self.get(V4L2_CTRL_WHICH_DEF_VAL)
        if default is not None:
            info.append(f"default={self.summarize(default)}")
        minimum, maximum = self.limits()
        if minimum is not None and maximum is not None:
            info.append(f"minimum={self.summarize(minimum)}")
            info.append(f"maximum={self.summarize(maximum)}")
        flags = self.get_flags_str()
        info.append(f"{flags=}")
        return Label(", ".join(info))


class RectCtrl(StructCtrl):
    """Rectangle control widget"""

    STRUCT = v4l2_rect
    TYPE_NAME = "Rect"

    def summarize(self, value):
        return (f"({value['left']},{value['top']})/"
                f"{value['width']}x{value['height']}")


class AreaCtrl(StructCtrl):
    """Area control widget"""

    STRUCT = v4l2_area
    TYPE_NAME = "Area"

    def summarize(self, value):
        return f"{value['width']}x{value['height']}"
