"""Download EPW files and create DDY files.

下载 EPW 文件, 生成 DDY 文件.
"""

from __future__ import annotations
from pathlib import Path
from typing import (
    Optional,
    Union,
    cast,
    TYPE_CHECKING,
)
from urllib.parse import unquote, urlparse
from urllib.request import urlretrieve

from ladybug.config import folders
from ladybug.epw import EPW
from ladybug.futil import unzip_file
from ladybug.stat import STAT

if TYPE_CHECKING:
    from os import PathLike

    from ..typing import WeatherFilePaths


def download_weathers(
    weather_url: str,
    folder: Optional[Union["PathLike[str]", str]] = None,
) -> "WeatherFilePaths":
    """Download EPW weather files from an EnergyPlus weather URL.

    从 EnergyPlus 的天气网址下载 EPW 天气文件.

    Args:
        weather_url: URL ending with ``.epw``, ``.zip``, or ``/all``.
            以 ``.epw``, ``.zip`` 或 ``/all`` 结尾的网址.
        folder: Optional download folder. Defaults to the Ladybug weather
            data folder.
            可选的下载文件夹, 默认为 Ladybug 的天气数据文件夹.

    Returns:
        A tuple containing EPW path, optional STAT path, and optional DDY path.
        EPW 路径, 以及可选的 STAT 路径和 DDY 路径.
    """
    weather_url = weather_url.strip()
    if not weather_url:
        raise ValueError(
            "The weather URL cannot be empty."
        )

    parsed_url = urlparse(weather_url)
    url_path = unquote(parsed_url.path)

    # Region \ Country \ State/Province/Prefecture \ xxx.epw or xxx.zip or all
    # 地区 \ 国家 \ 州或省 \ xxx.epw, xxx.zip 或 all
    url_path = Path(url_path)

    # url=xx.epw, suffix=.epw, name=xxx.epw, stem=xxx
    # url=xx.zip, suffix=.zip, name=xxx.zip, stem=xxx
    # url=/all, suffix empty, name=all, stem=all
    # 依次为网址, 扩展名, 文件名和不含扩展名的文件名.
    weather_suffix = url_path.suffix.lower()
    weather_stem = url_path.stem
    download_file_name = url_path.name

    is_lone_epw = weather_suffix == ".epw"
    is_all_url = weather_stem.lower() == "all" and not weather_suffix

    # Links that end with /all are outdated. The ZIP file is now on another server.
    # 以 /all 结尾的是旧链接, ZIP 文件现在在另一个服务器上.
    if is_all_url:
        # State or Province or Prefecture Name
        # 州或省的名称
        weather_name = url_path.parent.name
        weather_stem = weather_name

        # State or Province or Prefecture.zip
        # 州或省的名称.zip
        download_file_name = f"{weather_name}.zip"

        repl_section = f"{weather_name}/all"
        new_section = f"{weather_name}/{weather_name}.zip"

        weather_url = weather_url.replace(
            repl_section,
            new_section,
        )
        weather_url = weather_url.replace(
            "www.energyplus.net/weather-download",
            "energyplus-weather.s3.amazonaws.com",
        )
        weather_url = weather_url.replace(
            "energyplus.net/weather-download",
            "energyplus-weather.s3.amazonaws.com",
        )

        # Remove double slashes, but not those of https://.
        # 去掉重复的斜杠, 但保留 https:// 里的.
        https_len = len("https://")
        weather_url = (
            weather_url[:https_len]
            + weather_url[https_len:].replace("//", "/")
        )
    elif weather_suffix not in {".epw", ".zip"}:
        raise ValueError(
            "The weather URL must end with .epw, .zip, or /all."
        )

    folder_path = Path(cast(str, folders.default_epw_folder)) if folder is None else Path(folder)
    folder_path.mkdir(
        parents=True,
        exist_ok=True,
    )

    weather_folder = folder_path / weather_stem
    weather_folder.mkdir(
        parents=True,
        exist_ok=True,
    )

    epw_file = weather_folder / f"{weather_stem}.epw"
    stat_file = weather_folder / f"{weather_stem}.stat"
    ddy_file = weather_folder / f"{weather_stem}.ddy"

    # STAT and DDY files only come with a ZIP file.
    # 只有 ZIP 文件里才有 STAT 和 DDY 文件.
    if is_lone_epw:
        if not epw_file.is_file():
            urlretrieve(
                weather_url,
                str(epw_file),
            )
        return epw_file, None, None

    if not epw_file.is_file():
        zip_file_path = (
            folder_path / download_file_name
            if is_all_url
            else weather_folder / download_file_name
        )

        if not zip_file_path.is_file():
            urlretrieve(
                weather_url,
                str(zip_file_path),
            )

        unzip_file(
            str(zip_file_path),
            str(weather_folder),
        )

    return (
        epw_file,
        stat_file if stat_file.is_file() else None,
        ddy_file if ddy_file.is_file() else None,
    )


def weather_to_ddy(
    weather_file: Union["PathLike[str]", str],
    percentile: float = 0.4,
    monthly_cool: bool = False,
    folder: Optional[Union["PathLike[str]", str]] = None,
) -> Path:
    """Create a DDY file from an EPW or STAT weather file.

    由 EPW 或 STAT 文件生成 DDY 文件.

    Args:
        weather_file: EPW or STAT weather file.
            EPW 或 STAT 文件.
        percentile: Heating and cooling design day percentile from 0 to 50.
            采暖和制冷设计日的百分位数, 范围 0 到 50.
        monthly_cool: Whether to create monthly cooling design days.
            是否为每个月生成制冷设计日.
        folder: Optional output folder. Defaults to ``ddy`` in the Ladybug weather data
            folder.
            可选的输出文件夹, 默认为 Ladybug 天气数据文件夹里的 ``ddy``.

    Returns:
        Generated DDY file path.
        生成的 DDY 文件路径.
    """
    weather_path = Path(weather_file)
    if not weather_path.is_file():
        raise FileNotFoundError(
            f"The weather file was not found: {weather_path}"
        )
    if not 0.0 <= percentile <= 50.0:
        raise ValueError(
            f"The percentile must be between 0 and 50: {percentile}"
        )

    weather_suffix = weather_path.suffix.lower()
    is_epw = weather_suffix == ".epw"
    if weather_suffix not in {".epw", ".stat"}:
        raise ValueError(
            f"The weather file must end with .epw or .stat: {weather_path}"
        )

    folder_path = (
        Path(cast(str, folders.default_epw_folder)) / "ddy"
        if folder is None
        else Path(folder)
    )
    folder_path.mkdir(
        parents=True,
        exist_ok=True,
    )
    ddy_file_path = folder_path / f"{weather_path.stem}.ddy"

    if is_epw:
        epw = EPW(str(weather_path))
        ddy_file = (
            epw.to_ddy_monthly_cooling(
                str(ddy_file_path),
                percentile,
                # Percentile of the cooling design day of each month.
                # 每月制冷设计日的百分位数.
                2,
            )
            if monthly_cool
            else epw.to_ddy(
                str(ddy_file_path),
                percentile,
            )
        )
        return Path(ddy_file)

    stat = STAT(str(weather_path))
    ddy_file = (
        stat.to_ddy_monthly_cooling(
            str(ddy_file_path),
            percentile,
            2,
        )
        if monthly_cool
        else stat.to_ddy(
            str(ddy_file_path),
            percentile,
        )
    )
    return Path(cast(str, ddy_file))
