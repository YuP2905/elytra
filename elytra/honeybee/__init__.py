"""Energy and daylight simulation with Honeybee.

用 Honeybee 模拟能耗和采光.
"""

from __future__ import annotations

from ._warning import warning_filters

# Has to run before anything loads Honeybee.
# 必须在加载 Honeybee 之前运行.
warning_filters()
