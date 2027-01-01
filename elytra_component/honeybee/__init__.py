from __future__ import annotations

from ._warning import warning_filters

# Has to run before anything loads Honeybee.
warning_filters()
