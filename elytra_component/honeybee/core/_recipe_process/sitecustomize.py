# Python runs a file with this name at the start of every process. Only the
# processes of a recipe find this one, see recipe_environment in ../config.py.
#
# A recipe starts a new Python process for every step. For a small model, that takes
# much longer than the calculation, so skip what a step does not need.
#
# Python 启动每个进程时都会运行这个名称的文件. 只有 recipe 的进程能找到这一个,
# 见 ../config.py 的 recipe_environment.
#
# recipe 为每个步骤启动一个新的 Python 进程. 模型较小时, 启动比计算慢得多,
# 所以跳过步骤用不到的内容.
import os
import sys
from types import ModuleType

_PROGRAM = os.path.basename(sys.argv[0])

try:
    # Hides the warnings of outdated code. The rules are in honeybee/_warning.py.
    # 隐藏过时代码的警告, 规则在 honeybee/_warning.py.
    import elytra_component.honeybee

    if _PROGRAM.startswith("honeybee-radiance"):
        # Honeybee and Ladybug always load their extensions.
        #  The Radiance commands do not use these.
        # Honeybee 和 Ladybug 总会加载它们的扩展库, 但 Radiance 命令用不到.
        for _name in (
            "honeybee_display",
            "honeybee_doe2",
            "honeybee_energy",
            "honeybee_openstudio",
            "ladybug_comfort",
            "ladybug_display",
            "ladybug_radiance",
        ):
            sys.modules[_name] = ModuleType(_name)

        # Without this, a command searches for Radiance and finds the installed one.
        # 没有这一步, 命令会自己查找 Radiance, 找到的是已安装的版本.
        from honeybee_radiance.config import folders as hb_radiance_folders

        hb_radiance_folders.radiance_path = os.environ["ELYTRA_RADIANCE_PATH"]

    elif _PROGRAM == "run.py":
        from multiprocessing import Process

        from luigi.worker import TaskProcess
        import queenbee_local

        # A recipe takes port 8082 for a moment to see whether a luigi server uses it.
        # Another recipe that starts in this moment would then wait for a server that
        # does not exist, and fail.
        # recipe 会短暂占用 8082 端口, 判断是否有 luigi 服务器在使用它.
        # 这时启动的另一个 recipe 会等待并不存在的服务器, 然后失败.
        queenbee_local.local_scheduler = lambda: True

        def _start(self: TaskProcess) -> None:
            """Start a process only for a step that runs a command.

            The others wait for their parts, which the recipe itself can do.

            只为执行命令的步骤启动进程. 其他步骤只是等待它们的子步骤,
            recipe 自己的进程就能完成.

            Args:
                self: Process of a step.
                    一个步骤的进程.
            """
            if hasattr(self.task, "command"):
                Process.start(self)
            else:
                self.run()

        TaskProcess.start = _start
except Exception as error:
    # Python would only print the error and go on, with the installed Radiance.
    # 否则 Python 只会输出错误, 然后用已安装的 Radiance 继续运行.
    print(f"{__file__} failed: {error!r}", file=sys.stderr)
    os._exit(1)
