import curses
import string


def safe_addstr(window, y, x, string, attr=None):
    try:
        window.addstr(y, x, string, attr or curses.color_pair(0))
    except curses.error:
        # curses by design throw exception after writing to lower right corner
        # https://docs.python.org/3/library/curses.html#curses.window.addstr
        pass


def calc_width(current, total):
    try:
        return round(current / total)
    except ZeroDivisionError:
        return 0


class KeyBind:
    KEYBINDS = []

    def __init__(self, cls, key, handler, help_text, display=None):
        assert callable(handler)
        assert isinstance(key, str) or display is not None

        if isinstance(key, int):
            key = chr(key)

        self.cls = cls
        self.key = key
        self.handler = handler
        self.help_text = help_text
        self.display = display or key

        KeyBind.KEYBINDS.append(self)

    @staticmethod
    def get_handler(cls, key):
        """Search and return key handler registered for `cls` and `key`"""

        try:
            return next(
                filter(lambda k: k.cls == cls and k.key == key,
                       KeyBind.KEYBINDS))
        except StopIteration:
            return None

    def __call__(self, other):
        return self.handler(other)


class Widget:

    @property
    def value(self):
        return self._value

    @value.setter
    def value(self, value):
        self._value = value

    def draw(self, window, w, h, x, y, color):
        """
        Draws text on the provided window.
        Passed arguments `w`, `h`, `x` and `y` tell where and how big
        is the box for the Widget. Color is a color parameter of
        curses addstr.
        """

        pass

    def on_keypress(self, key):
        """
        Default keypress resolver. First searches for
        registered handler. If there is one, it runs it.
        If there is no registered handler or event wasn't
        exhausted, returns True
        """

        handler = KeyBind.get_handler(self.__class__, key)

        if handler is not None:
            return handler(self)
        else:
            return True


class Row(Widget):
    """
    Row of widgets
    On draw, it draws contained widgets with given
    space distributed by values in `columns` field.
    Last widget in row, gets remaining width to
    fill given space.
    """

    def __init__(self, *widgets, columns=None):
        self.widgets = list(widgets)
        self.columns = columns or [1 for _ in widgets]
        assert len(self.columns) == len(self.widgets)

    def draw(self, window, w, h, x, y, color):
        total = 0
        for i, (widget, col) in enumerate(zip(self.widgets, self.columns)):
            if i == len(self.widgets) - 1:
                widget_w = w - total
            else:
                widget_w = calc_width(w * col, sum(self.columns))
            if widget_w > 0:
                widget.draw(window, widget_w, h, x + total, y, color)
                total += widget_w


class Label(Widget):
    """
    Label with text inside
    Text can be aligned to the right, left or centered
    When there is not enough space, it is trimmed
    and one character '…' ellipsis is added at the end.
    """

    def __init__(self, text="", align="left"):
        assert align in ["left", "center", "right"]
        self.text = str(text)
        self.align = align

    def update(self, value):
        self.text = str(value)

    def draw(self, window, w, h, x, y, color):
        render = ""
        if len(self.text) > w:
            render = self.text[:w - 1] + "…"
        elif self.align == "left":
            render = self.text.ljust(w)
        elif self.align == "center":
            render = self.text.center(w)
        elif self.align == "right":
            render = self.text.rjust(w)

        safe_addstr(window, y, x, render, color)


class TextField(Widget):
    """
    Editable, single line text field
    Doesn't resolve events on its own.
    Requires another widget witch will catch events
    for it and manipulate its state.
    """

    def __init__(self, value="", align="left"):
        assert align in ["left", "center", "right"]
        self.value = str(value)
        self.align = align
        self.in_edit = False

    def draw(self, window, w, h, x, y, color):
        self.value = str(self.value)
        render = self.buffer if self.in_edit else self.value
        if len(render) > w:
            render = render[:w - 1] + "…"
        elif self.align == "left":
            render = render.ljust(w)
        elif self.align == "center":
            render = render.center(w)
        elif self.align == "right":
            render = render.rjust(w)

        f = color | curses.A_ITALIC

        if self.in_edit:
            safe_addstr(window, y, x, render, f | curses.A_REVERSE)
        else:
            safe_addstr(window, y, x, render, f)

    def edit(self):
        """
        Switches from non-edit to edit mode
        and vice versa. Copies previous text
        to the `buffer` field, which should
        be modified. On exit from edit mode
        it copies `buffer` to `value`.
        """

        if not self.in_edit:
            self.buffer = self.value
            self.in_edit = True
        else:
            self.value = self.buffer
            self.in_edit = False

    def abort(self):
        """
        Aborts edit mode clearing buffer
        and restoring previous value.
        """

        self.in_edit = False


class Checkbox(Widget):
    """
    Simple checkbox widget
    Stores boolean and depending on value
    draws empty or checked box.
    """

    def __init__(self, value=False):
        self.value = value

    def draw(self, window, w, h, x, y, color):
        render = ("[x]" if self.value else "[ ]").center(w)
        safe_addstr(window, y, x, render, color)


class TrueFalse(Widget):
    """
    More fancy checkbox
    Draws '[ ] False [ ] True' and depending on value
    checks box of one of them
    """

    def __init__(self, value=False):
        self.value = value

    def draw(self, window, w, h, x, y, color):
        fbox, tbox = "[ ]", "[x]"
        fcolor, tcolor = curses.A_NORMAL, color | curses.A_BOLD

        if not self.value:
            fbox, tbox = tbox, fbox
            fcolor, tcolor = tcolor, fcolor

        Label(fbox + " False", align="center").draw(window, w // 2, h, x, y,
                                                    fcolor)
        Label(tbox + " True", align="center").draw(window, w - w // 2, h,
                                                   x + w // 2, y, tcolor)


class Menu(Widget):
    """
    Single choice menu
    Takes dictionary of options, that is
    pairs of 'value: displayed text'. Draws
    `< option text >' and if the selected option
    is first or last, hides one of the arrows.
    """

    def __init__(self, options={}, selected=None):
        self.options = options
        self.keys = list(options.keys())
        assert 0 < len(self.keys)

        if selected is not None:
            assert selected in options.keys()
            self.selected = self.keys.index(selected)
        else:
            self.selected = 0

    @property
    def value(self):
        return self.keys[self.selected]

    @value.setter
    def value(self, value):
        if value is not None and value in self.options.keys():
            self.selected = self.keys.index(value)

    def next(self):
        if self.selected + 1 <= len(self.keys) - 1:
            self.selected = self.selected + 1

    def prev(self):
        if self.selected - 1 >= 0:
            self.selected = self.selected - 1

    def draw(self, window, w, h, x, y, color):
        pre = "<" if self.selected > 0 else " "
        post = ">" if self.selected < len(self.keys) - 1 else " "
        middle = str(self.options[self.value])
        if w < len(middle) + 2:
            middle = middle[:w - 3] + "…"
        render = pre + middle.center(w - 2) + post
        safe_addstr(window, y, x, render, color)


class Bar(Widget):
    """
    Bar with a marker
    Displays a number selection, by showing
    a circle on a number line.
    """

    def __init__(self, min, max, value=None):
        self.value = value if value is not None else min
        self.min = min
        self.max = max

    def draw(self, window, w, h, x, y, color):
        filled_w = calc_width(w * (self.value - self.min),
                              (self.max - self.min))
        empty_w = w - filled_w

        safe_addstr(window, y, x, " " * filled_w, color | curses.A_REVERSE)
        safe_addstr(window, y, x + filled_w, " " * empty_w,
                    curses.color_pair(7))


class BarLabeled(Bar):
    """Bar containing a label"""

    def __init__(self, min, max, value=None, label_position="left"):
        super().__init__(min, max, value)

        assert label_position in ["left", "right"]
        self.label_position = label_position

    def draw(self, window, w, h, x, y, color):
        text = str(self.value)
        if len(text) > w:
            render = "…" + text[len(text) - w + 1:]
        else:
            render = text.center(w)

        filled_w = calc_width(w * (self.value - self.min),
                              (self.max - self.min))

        # if widget is selected
        if color == curses.color_pair(3) | curses.A_BOLD:
            empty_color = curses.color_pair(8) | curses.A_BOLD
        else:
            empty_color = curses.color_pair(7)

        safe_addstr(window, y, x, render[:filled_w], color | curses.A_REVERSE)
        safe_addstr(window, y, x + filled_w, render[filled_w:], empty_color)


class Button(Widget):
    """
    Simple button
    Right now it's just a label inside of square brackets
    """

    def __init__(self, text):
        self.text = text

    def draw(self, window, w, h, x, y, color):
        render = "[" + self.text.center(w - 2) + "]"
        safe_addstr(window, y, x, render, color)


class TabbedView(Widget):

    def __init__(self, widgets, titles=None, selected=None):
        assert 0 < len(widgets)
        self.widgets = widgets

        if titles is not None:
            assert len(titles) == len(widgets)
            self.titles = titles
        else:
            self.titles = [w.value for w in widgets]

        if selected is not None:
            assert 0 < selected < len(widgets) - 1
            self.selected = selected
        else:
            self.selected = 0

    def next(self):
        self.selected = (self.selected + 1) % len(self.widgets)

    def prev(self):
        self.selected = (self.selected - 1) % len(self.widgets)

    def draw(self, window, w, h, x, y):
        tab_w = w // len(self.widgets)

        for i, title in enumerate(self.titles):
            tab_color = curses.color_pair(7)
            if i == self.selected:
                tab_color |= curses.A_REVERSE

            if i == len(self.titles) - 1:
                tw = w - tab_w * i
            else:
                tw = tab_w - 2

            Label(title, align="center").draw(window, tw, 1, x + i * tab_w, y,
                                              tab_color)

        self.widgets[self.selected].draw(window, w, h - 2, x, y + 2)

    def on_keypress(self, key):
        should_continue = self.widgets[self.selected].on_keypress(key)
        if should_continue:
            return super().on_keypress(key)


class Cell:
    """Single integer value edited by GridEditor, with its constraints"""

    def __init__(self, value, minimum, maximum, step=1, default=None):
        self.value = value
        self.minimum = minimum
        self.maximum = maximum
        self.step = step or 1
        self.default = value if default is None else default

    def set(self, value):
        self.value = int(max(self.minimum, min(self.maximum, value)))

    def copy(self):
        return Cell(self.default, self.minimum, self.maximum, self.step,
                    self.default)


class GridEditor(Widget):
    """
    Editor of a list of integer cells laid out in a grid.
    It is meant to be drawn in place of the list of controls and to
    receive all keypresses until it is closed.

    Each row holds `row_len` cells or, when it is None, as many cells
    as fit the width. `row_label(i)` returns the label of the row
    starting with cell `i`, `cell_label(i)` the name of cell `i`.
    Typing a number replaces the value of the selected cell.
    When `resizable`, cells can be added and removed within
    `min_cells` and `max_cells` limits.

    Calls `on_close(values)` when changes are applied
    and `on_close(None)` when they are discarded.
    """

    def __init__(
        self,
        title,
        cells,
        on_close,
        row_len=None,
        col_labels=None,
        row_label=None,
        cell_label=None,
        read_only=False,
        resizable=False,
        min_cells=1,
        max_cells=None,
    ):
        assert 0 < len(cells)
        self.title = title
        self.cells = cells
        self.on_close = on_close
        self.row_len = row_len
        self.col_labels = col_labels
        self.row_label = row_label or (lambda i: f"[{i}]")
        self.cell_label = cell_label or (lambda i: f"[{i}]")
        self.read_only = read_only
        self.resizable = resizable and not read_only
        self.min_cells = min_cells
        self.max_cells = max_cells

        self.selected = 0
        self.input = None
        self.message = ""
        self.top_row = 0
        self.left_col = 0
        self.drawn_row_len = row_len or 1

        self.cell_w = 1 + max(
            len(str(v)) for c in cells
            for v in (c.minimum, c.maximum, c.value))
        if col_labels is not None:
            self.cell_w = max(self.cell_w,
                              1 + max(len(str(l)) for l in col_labels))

    @property
    def values(self):
        return [c.value for c in self.cells]

    @property
    def cell(self):
        return self.cells[self.selected]

    def close(self, apply):
        self.apply_input()
        self.on_close(self.values if apply and not self.read_only else None)

    def enter(self):
        """Confirms typed number, or applies changes if not typing"""

        if self.input is not None:
            self.apply_input()
        else:
            self.close(apply=True)

    def escape(self):
        """Discards typed number, or discards changes if not typing"""

        if self.input is not None:
            self.input = None
        else:
            self.close(apply=False)

    def move(self, delta):
        self.apply_input()
        self.selected = max(0, min(len(self.cells) - 1, self.selected + delta))

    def prev(self):
        self.move(-1)

    def next(self):
        self.move(+1)

    def up(self):
        self.move(-self.drawn_row_len)

    def down(self):
        self.move(+self.drawn_row_len)

    def change(self, steps):
        if not self.read_only:
            self.input = None
            self.cell.set(self.cell.value + steps * self.cell.step)

    def set_min(self):
        self.change(float("-inf"))

    def set_max(self):
        self.change(float("inf"))

    def set_default(self):
        if not self.read_only:
            self.input = None
            self.cell.set(self.cell.default)

    def apply_input(self):
        if self.input is None:
            return

        try:
            self.cell.set(int(self.input))
        except ValueError:
            self.message = f"Invalid number: {self.input!r}"
        self.input = None

    def append(self):
        """Inserts a new cell, with default value, after the selected one"""

        if not self.resizable:
            self.message = "Number of elements is fixed"
        elif self.max_cells is not None and len(self.cells) >= self.max_cells:
            self.message = f"At most {self.max_cells} elements allowed"
        else:
            self.apply_input()
            self.cells.insert(self.selected + 1, self.cell.copy())
            self.selected += 1

    def remove(self):
        """Removes the selected cell"""

        if not self.resizable:
            self.message = "Number of elements is fixed"
        elif len(self.cells) <= self.min_cells:
            self.message = f"At least {self.min_cells} elements required"
        else:
            self.input = None
            del self.cells[self.selected]
            self.selected = min(self.selected, len(self.cells) - 1)

    def on_keypress(self, key):
        """
        Handles all the keys, so that they don't trigger
        any actions of widgets hidden behind the editor
        """

        self.message = ""

        if self.read_only:
            pass
        elif key in string.digits or (key == "-" and not self.input):
            self.input = (self.input or "") + key
            return
        elif (key in ("\x7f", "\b", chr(curses.KEY_BACKSPACE))
              and self.input is not None):
            self.input = self.input[:-1]
            return

        super().on_keypress(key)

    def draw(self, window, w, h, x, y, color):
        hint = "⏎/Esc close" if self.read_only else "⏎ apply, Esc cancel"
        Label(f"{self.title} ({hint})").draw(window, w, 1, x, y,
                                             color | curses.A_BOLD)

        label_w = len(self.row_label(len(self.cells) - 1)) + 1
        fit = max(1, (w - label_w) // self.cell_w)
        row_len = self.row_len or min(fit, len(self.cells))
        self.drawn_row_len = row_len
        visible_cols = min(row_len, fit)

        # scroll horizontally, so that the selected cell is visible
        col = self.selected % row_len
        if col < self.left_col:
            self.left_col = col
        elif col >= self.left_col + visible_cols:
            self.left_col = col - visible_cols + 1
        self.left_col = min(self.left_col, row_len - visible_cols)
        cols = range(self.left_col, self.left_col + visible_cols)

        # scroll vertically, so that the selected cell is visible
        body_h = max(1, h - 3)
        row = self.selected // row_len
        if row < self.top_row:
            self.top_row = row
        elif row >= self.top_row + body_h:
            self.top_row = row - body_h + 1

        col_labels = self.col_labels or range(row_len)
        header = " " * label_w + "".join(
            str(col_labels[c]).rjust(self.cell_w) for c in cols)
        Label(header).draw(window, w, 1, x, y + 1, color | curses.A_DIM)

        rows = (len(self.cells) + row_len - 1) // row_len
        for r in range(self.top_row, min(rows, self.top_row + body_h)):
            ry = y + 2 + r - self.top_row
            Label(self.row_label(r * row_len)).draw(window, label_w, 1, x, ry,
                                                    color | curses.A_DIM)
            for i, c in enumerate(cols):
                idx = r * row_len + c
                if idx >= len(self.cells):
                    break

                text = str(self.cells[idx].value)
                attr = color
                if idx == self.selected:
                    attr |= curses.A_REVERSE
                    if self.input is not None:
                        text = self.input + "_"
                safe_addstr(window, ry, x + label_w + i * self.cell_w,
                            text.rjust(self.cell_w), attr)

        c = self.cell
        info = (f"{self.cell_label(self.selected)} = {c.value}, "
                f"min={c.minimum}, max={c.maximum}, step={c.step}, "
                f"default={c.default}, elements={len(self.cells)}")
        if self.message:
            info += f" -- {self.message}"
        Label(info).draw(window, w, 1, x, y + h - 1, color)
