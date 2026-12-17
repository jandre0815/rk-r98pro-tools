@echo off
rem SPDX-License-Identifier: GPL-2.0-or-later
rem Green-blue fireplace on the RK R98 Pro (live frames, nothing saved to the keyboard).
rem Close this window or press Ctrl+C to stop; the keyboard returns to its own effect.
cd /d "%~dp0"
python rk_fire.py --style fireplace --palette greenblue --speed 1.3 --dim-share 0.3 --dim-level 0.25
