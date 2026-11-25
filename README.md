# pyvidctrl

Copyright (c) 2018-2021 [Antmicro](https://www.antmicro.com)

A small python utility for controlling video4linux cameras.
It queries user-controls from the v4l2 devices and creates a TUI to display and adjust their values.

Features vi-like keybindings.

![](img/shot.png)

## Keybindings

|  Key  | Function                                                 |
|-------|----------------------------------------------------------|
|   q   | quit app                                                 |
|   ?   | toggle help                                              |
|   s   | toggle statusline                                        |
|  ⇧ ⇆  | select previous tab                                      |
|   ⇆   | select next tab                                          |
|   d   | reset to default                                         |
|   D   | reset all to default                                     |
| k / ↑ | select previous control                                  |
| j / ↓ | select next control                                      |
| u / , | decrease value by step                                   |
| p / . | increase value by step                                   |
| U / < | decrease value by 10 steps                               |
| P / > | increase value by 10 steps                               |
| h / ← | decrease value by 1% / set value false / previous choice |
| l / → | increase value by 1% / set value true / next choice      |
|H / ⇧ ←| decrease value by 10%                                    |
|L / ⇧ →| increase value by 10%                                    |
| ^ / ⇤ | set value to minimum                                     |
| $ / ⇥ | set value to maximum                                     |
|   ⏎   | negate value / click button / open editor                |

### Array and compound controls

Array controls (e.g. U8, U16, U32 arrays) and compound controls (rectangle, area) are shown as a summary of their values.
Pressing ⏎ opens an editor in place of the list of controls, with the last dimension of the array laid out as columns.
Changes are written to the device only when they are applied.

|  Key  | Function                                                 |
|-------|----------------------------------------------------------|
| h / ← | select previous element                                  |
| l / → | select next element                                      |
| k / ↑ | select element above                                     |
| j / ↓ | select element below                                     |
| u / , | decrease value by step                                   |
| p / . | increase value by step                                   |
| U / < | decrease value by 10 steps                               |
| P / > | increase value by 10 steps                               |
| ^ / ⇤ | set value to minimum                                     |
| $ / ⇥ | set value to maximum                                     |
|   d   | reset value to default                                   |
| 0-9 - | type in a value, confirm it with ⏎, discard it with Esc  |
|   a   | append element (dynamic arrays only)                     |
|   x   | remove element (dynamic arrays only)                     |
|   ⏎   | apply changes and close the editor                       |
|  Esc  | discard changes and close the editor                     |

Resetting all controls to default (D) and restoring stored values (-r) skip buttons, as well as read-only and inactive controls.


## Command Line Options

| Option | Description                                                                                             |
|--------|---------------------------------------------------------------------------------------------------------|
| -r     | Restore current parameter values. Optionally takes a filename as an argument and restores from that file. If no filename is specified, it restores from a file named '.pyvidctrl-' followed by the driver name. |
| -s     | Store current parameter values. Optionally takes a filename as an argument and saves to that file. If no filename is specified, it saves to a file named '.pyvidctrl-' followed by the driver name. |
| -d     | Specifies the path to the camera device node or its ID. Default is "/dev/video0".                      |


## Installation

    pip install git+https://github.com/antmicro/pyvidctrl
