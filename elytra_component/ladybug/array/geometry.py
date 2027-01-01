"""Convert points, lines, and meshes to coordinate arrays.

把点, 线和 mesh 转换成坐标数组.
"""

from __future__ import annotations

from typing import (
    List,
    Tuple,
    Union,
    cast,
    TYPE_CHECKING,
)
from collections.abc import Sequence

from ladybug_geometry.geometry2d.pointvector import Point2D, Vector2D
from ladybug_geometry.geometry3d.plane import Plane
from ladybug_geometry.geometry3d.pointvector import Point3D, Vector3D
import numpy as np

if TYPE_CHECKING:
    from ladybug_geometry.geometry2d.line import LineSegment2D
    from ladybug_geometry.geometry2d.mesh import Mesh2D
    from ladybug_geometry.geometry2d.polygon import Polygon2D
    from ladybug_geometry.geometry2d.polyline import Polyline2D
    from ladybug_geometry.geometry3d.line import LineSegment3D
    from ladybug_geometry.geometry3d.mesh import Mesh3D
    from ladybug_geometry.geometry3d.polyline import Polyline3D
    from numpy.typing import NDArray

    from ..typing import LadybugPointVector


def points_vectors_2_array(
    points_vectors: Union[
        Sequence["LadybugPointVector"],
        "LadybugPointVector",
    ],
) -> "NDArray[np.float64]":
    """Convert Ladybug point or vector objects to a coordinate array.

    把 Ladybug 的点或向量转换成坐标数组.

    Args:
        points_vectors: One point or vector, or a sequence of points or vectors.
            一个点或向量, 或者它们的序列.

    Returns:
        A float64 coordinate array.
        float64 坐标数组.
    """
    if isinstance(
        points_vectors,
        (
            Point2D,
            Vector2D,
            Point3D,
            Vector3D,
        ),
    ):
        point_vector_values: Sequence["LadybugPointVector"] = (points_vectors,)
    else:
        point_vector_values = points_vectors

    return np.asarray(
        [
            pt_vec.to_array()
            for pt_vec in point_vector_values
        ],
        dtype=np.float64,
    )


def locations_to_array(
    locations: Sequence[Union[Point2D, Point3D, Plane]],
) -> "NDArray[np.float64]":
    """Convert Ladybug point locations or plane origins to a coordinate array.

    把 Ladybug 的点或平面原点转换成坐标数组.

    Args:
        locations: Points or planes. Plane inputs use their origin points.
            点或平面, 平面使用它的原点.

    Returns:
        A float64 coordinate array.
        float64 坐标数组.
    """
    points: List[Union[Point2D, Point3D]] = []
    for loc in locations:
        points.append(
            loc.o
            if isinstance(loc, Plane)
            else loc
        )

    return points_vectors_2_array(points)


def mesh_face_arrays(
    mesh: Union["Mesh2D", "Mesh3D"],
) -> Tuple["NDArray[np.float64]", ...]:
    """Convert every Ladybug mesh face to a coordinate array.

    把 Ladybug mesh 的每个面转换成坐标数组.

    Args:
        mesh: Ladybug 2D or 3D mesh.
            Ladybug 的 2D 或 3D mesh.

    Returns:
        Face coordinate arrays ordered by mesh face order.
        每个面的坐标数组, 顺序和 mesh 的面相同.
    """
    face_vertices = cast(
        Sequence[Sequence[Union[Point2D, Point3D]]],
        mesh.face_vertices,
    )
    return tuple(
        points_vectors_2_array(f_vert)
        for f_vert in face_vertices
    )


def geometry_to_array(
    geometry: Union[
        "LineSegment2D",
        "LineSegment3D",
        "Polygon2D",
        "Polyline2D",
        "Polyline3D",
    ],
) -> "NDArray[np.float64]":
    """Convert ordered Ladybug line or polygon geometry to coordinates.

    把 Ladybug 的线段, 折线或多边形转换成坐标数组.

    Args:
        geometry: Ladybug line segment, polyline, or 2D polygon.
            Ladybug 的线段, 折线或 2D 多边形.

    Returns:
        A float64 coordinate array ordered along the geometry boundary.
        沿几何边界排列的 float64 坐标数组.
    """
    segments = cast(
        "Sequence[Union[LineSegment2D, LineSegment3D, Polyline2D, Polyline3D]]",
        geometry.segments,
    )
    # Every segment begins where the previous one ends.
    # 每条线段的起点就是上一条的终点.
    points: List[Union[Point2D, Point3D]] = [
        cast(Union[Point2D, Point3D], segments[0].p1),
    ]
    points.extend(
        cast(Union[Point2D, Point3D], segment.p2)
        for segment in segments
    )
    return points_vectors_2_array(
        points
    )


def coordinates_to_2d(
    coordinates: "NDArray[np.float64]",
) -> "NDArray[np.float64]":
    """Return XY coordinates from a 2D or 3D coordinate array.

    从 2D 或 3D 坐标数组取出 XY 坐标.

    Args:
        coordinates: Coordinate array with shape ``(n, 2)`` or ``(n, 3)``.
            形状为 ``(n, 2)`` 或 ``(n, 3)`` 的坐标数组.

    Returns:
        Coordinate array with shape ``(n, 2)``.
        形状为 ``(n, 2)`` 的坐标数组.
    """
    if coordinates.ndim != 2 or coordinates.shape[1] not in (2, 3):
        raise ValueError(
            "Coordinates must have shape (n, 2) or (n, 3)."
        )
    return np.take(
        coordinates,
        (
            0,
            1,
        ),
        axis=1,
    )


def coordinates_to_3d(
    coordinates: "NDArray[np.float64]",
    z: float = 0.0,
) -> "NDArray[np.float64]":
    """Return XYZ coordinates, embedding 2D coordinates at a Z value.

    返回 XYZ 坐标, 2D 坐标会补上 Z 值.

    Args:
        coordinates: Coordinate array with shape ``(n, 2)`` or ``(n, 3)``.
            形状为 ``(n, 2)`` 或 ``(n, 3)`` 的坐标数组.
        z: Z value used when embedding 2D coordinates.
            2D 坐标补上的 Z 值.

    Returns:
        Coordinate array with shape ``(n, 3)``.
        形状为 ``(n, 3)`` 的坐标数组.
    """
    if coordinates.ndim != 2 or coordinates.shape[1] not in (2, 3):
        raise ValueError(
            "Coordinates must have shape (n, 2) or (n, 3)."
    )
    if coordinates.shape[1] == 3:
        return coordinates
    n_rows = int(coordinates.shape[0])
    return np.column_stack(
        (
            coordinates,
            np.full(
                n_rows,
                z,
                dtype=np.float64,
            ),
        )
    )
