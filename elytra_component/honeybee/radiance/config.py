"""Radiance parameters for each detail level, and the defaults of the recipes.

每种精度的 Radiance 参数, 以及 recipe 的默认参数.
"""

from __future__ import annotations

from typing import Dict

from .typing import (
    RadianceOptionTuple,
)


# Values for low, medium, and high detail, the same as in the official Grasshopper
# component "HB Radiance Parameter".
# 依次为 low, medium, high 精度的值, 和官方 Grasshopper 组件
# "HB Radiance Parameter" 相同.
RTRACE_OPTIONS: Dict[str, RadianceOptionTuple] = {
    "ab": (2, 3, 6),  # ambient bounces, 环境光反射次数
    "ad": (512, 2048, 4096),  # ambient divisions, 环境光采样数
    "as_": (128, 2048, 4096),  # ambient super-samples, 环境光补充采样数
    "ar": (16, 64, 128),  # ambient resolution, 环境光插值的分辨率
    "aa": (0.25, 0.2, 0.1),  # ambient accuracy, 环境光插值的允许误差
    "dj": (0, 0.5, 1),  # direct jitter, 光源采样点的随机偏移
    "ds": (0.5, 0.25, 0.05),  # direct sampling, 光源细分的比例
    "dt": (0.5, 0.25, 0.15),  # direct threshold, 忽略较弱光源的阈值
    "dc": (0.25, 0.5, 0.75),  # direct certainty, 直射计算的确定性
    "dr": (0, 1, 3),  # direct relays, 次级光源的传递次数
    "dp": (64, 256, 512),  # direct pretest density, 次级光源的预测试密度
    "st": (0.85, 0.5, 0.15),  # specular threshold, 镜面反射采样的阈值
    "lr": (4, 6, 8),  # limit reflections, 光线的最多反射次数
    "lw": (0.05, 0.01, 0.005),  # limit weight, 光线的最小权重
    "ss": (0, 0.7, 1),  # specular sampling, 镜面反射的采样程度
}

RPICT_OPTIONS: Dict[str, RadianceOptionTuple] = {
    "ab": (2, 3, 6),
    "ad": (512, 2048, 4096),
    "as_": (128, 2048, 4096),
    "ar": (16, 64, 128),
    "aa": (0.25, 0.2, 0.1),
    "ps": (8, 4, 2),  # pixel sampling, 像素采样间距
    "pt": (0.15, 0.10, 0.05),  # pixel threshold, 像素差异的阈值
    "pj": (0.6, 0.9, 0.9),  # pixel jitter, 像素采样点的随机偏移
    "dj": (0, 0.5, 1),
    "ds": (0.5, 0.25, 0.05),
    "dt": (0.5, 0.25, 0.15),
    "dc": (0.25, 0.5, 0.75),
    "dr": (0, 1, 3),
    "dp": (64, 256, 512),
    "st": (0.85, 0.5, 0.15),
    "lr": (4, 6, 8),
    "lw": (0.05, 0.01, 0.005),
    "ss": (0, 0.7, 1),
}

RFLUXMTX_OPTIONS: Dict[str, RadianceOptionTuple] = {
    "ab": (3, 5, 6),
    "ad": (5000, 15000, 25000),
    "as_": (128, 2048, 4096),
    "ds": (0.5, 0.25, 0.05),
    "dt": (0.5, 0.25, 0.15),
    "dc": (0.25, 0.5, 0.75),
    "dr": (0, 1, 3),
    "dp": (64, 256, 512),
    "st": (0.85, 0.5, 0.15),
    "lr": (4, 6, 8),
    "lw": (0.000002, 0.000000667, 0.0000004),
    "ss": (0, 0.7, 1),
    "c": (1, 1, 1),  # accumulated rays per record, 每条记录累计的光线数
}

# Radiance program whose parameters a recipe uses.
# recipe 使用哪个 Radiance 程序的参数.
RECIPE_TYPES: Dict[str, str] = {
    "0": "rtrace",
    "point-in-time-grid": "rtrace",
    "daylight-factor": "rtrace",
    "rtrace": "rtrace",
    "1": "rpict",
    "point-in-time-image": "rpict",
    "rpict": "rpict",
    "2": "rfluxmtx",
    "annual": "rfluxmtx",
    "rfluxmtx": "rfluxmtx",
}

# Position of a detail level in the tables above.
# 精度在上面表格里的位置.
DETAIL_LEVELS: Dict[str, int] = {
    "0": 0,
    "low": 0,
    "1": 1,
    "medium": 1,
    "2": 2,
    "high": 2,
}

RADIANCE_OPTION_MAP: Dict[str, Dict[str, RadianceOptionTuple]] = {
    "rtrace": RTRACE_OPTIONS,
    "rpict": RPICT_OPTIONS,
    "rfluxmtx": RFLUXMTX_OPTIONS,
}

# Official defaults of the recipes.
# recipe 的官方默认值.
DEFAULT_ANNUAL_DAYLIGHT_THRESHOLDS = "-t 300 -lt 100 -ut 3000"
DEFAULT_ANNUAL_DAYLIGHT_RADIANCE_PARAMETERS = "-ab 2 -ad 5000 -lw 2e-05 -dr 0"
DEFAULT_ANNUAL_IRRADIANCE_RADIANCE_PARAMETERS = "-ab 2 -ad 5000 -lw 2e-05 -dr 0"
DEFAULT_CUMULATIVE_RADIATION_RADIANCE_PARAMETERS = "-ab 2 -ad 5000 -lw 2e-05"
DEFAULT_POINT_IN_TIME_GRID_RADIANCE_PARAMETERS = "-ab 2 -aa 0.1 -ad 2048 -ar 64"
DEFAULT_DAYLIGHT_FACTOR_RADIANCE_PARAMETERS = "-ab 2 -aa 0.1 -ad 2048 -ar 64"
