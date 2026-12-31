# luigi has no type information. This is the only name that this project uses.
from multiprocessing import Process


class TaskProcess(Process):
    task: object
