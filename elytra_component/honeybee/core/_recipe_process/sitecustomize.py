# Python runs a file with this name at the start of every process. Only the
# processes of a recipe find this one, see recipe_environment in ../config.py.
#
# A recipe starts a new Python process for every step. For a small model, that takes
# much longer than the calculation, so skip what a step does not need.
import os
import sys
from types import ModuleType

_PROGRAM = os.path.basename(sys.argv[0])

try:
    # Hides the warnings of outdated code. The rules are in honeybee/_warning.py.
    import elytra_component.honeybee

    if _PROGRAM.startswith("honeybee-radiance"):
        # Honeybee and Ladybug always load their extensions.
        #  The Radiance commands do not use these.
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
        from honeybee_radiance.config import folders as hb_radiance_folders

        hb_radiance_folders.radiance_path = os.environ["ELYTRA_RADIANCE_PATH"]

    elif _PROGRAM == "run.py":
        from multiprocessing import Process

        from luigi.worker import TaskProcess
        import queenbee_local

        # A recipe takes port 8082 for a moment to see whether a luigi server uses it.
        # Another recipe that starts in this moment would then wait for a server that
        # does not exist, and fail.
        queenbee_local.local_scheduler = lambda: True

        def _start(self: TaskProcess) -> None:
            """Start a process only for a step that runs a command.

            The others wait for their parts, which the recipe itself can do.

            Args:
                self: Process of a step.
            """
            if hasattr(self.task, "command"):
                Process.start(self)
            else:
                self.run()

        TaskProcess.start = _start
except Exception as error:
    # Python would only print the error and go on, with the installed Radiance.
    print(f"{__file__} failed: {error!r}", file=sys.stderr)
    os._exit(1)
